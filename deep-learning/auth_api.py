"""Credential login endpoints. Production secrets are environment supplied."""

from __future__ import annotations

import hmac
import os

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field

from security import WindowRateLimiter, create_session, verify_password


router = APIRouter(prefix="/auth", tags=["authentication"])
login_limiter = WindowRateLimiter(limit=10, window_seconds=900)
AUTH_REQUIRED = os.getenv("APP_ENV", "development").lower() == "production"
ADMIN_USERNAME = os.getenv("ADMIN_USERNAME", "")
ADMIN_PASSWORD_HASH = os.getenv("ADMIN_PASSWORD_HASH", "")
SESSION_SECRET = os.getenv("SESSION_SECRET", "")
SESSION_COOKIE = "disasterx_session"


def validate_auth_configuration() -> None:
    if AUTH_REQUIRED and (not ADMIN_USERNAME or not ADMIN_PASSWORD_HASH or len(SESSION_SECRET.encode()) < 32):
        raise RuntimeError("Production requires ADMIN_USERNAME, ADMIN_PASSWORD_HASH and a 32-byte SESSION_SECRET.")
    if ADMIN_PASSWORD_HASH and not ADMIN_PASSWORD_HASH.startswith("pbkdf2_sha256$"):
        raise RuntimeError("ADMIN_PASSWORD_HASH must be created by security.hash_password().")


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=128)
    password: str = Field(min_length=1, max_length=1024)


@router.get("/status")
def auth_status(request: Request):
    from security import verify_session
    user = verify_session(request.cookies.get(SESSION_COOKIE), SESSION_SECRET) if AUTH_REQUIRED else None
    return {"authentication_required": AUTH_REQUIRED, "authenticated": bool(user), "username": user}


@router.post("/login")
def login(payload: LoginRequest, request: Request, response: Response):
    if not AUTH_REQUIRED:
        raise HTTPException(status_code=404, detail="Authentication is configured only for production deployments.")
    address = request.client.host if request.client else "unknown"
    if not login_limiter.allow(address):
        raise HTTPException(status_code=429, detail="Too many sign-in attempts. Try again later.")
    username_ok = hmac.compare_digest(payload.username.encode(), ADMIN_USERNAME.encode())
    password_ok = verify_password(payload.password, ADMIN_PASSWORD_HASH)
    if not (username_ok and password_ok):
        raise HTTPException(status_code=401, detail="Sign-in failed. Check your credentials.")
    token = create_session(ADMIN_USERNAME, SESSION_SECRET)
    secure = request.headers.get("x-forwarded-proto", request.url.scheme).split(",", 1)[0].strip().lower() == "https"
    response.set_cookie(SESSION_COOKIE, token, max_age=12 * 60 * 60, httponly=True, secure=secure, samesite="strict", path="/")
    return {"authenticated": True, "username": ADMIN_USERNAME}


@router.post("/logout")
def logout(response: Response):
    response.delete_cookie(SESSION_COOKIE, path="/", httponly=True, secure=AUTH_REQUIRED, samesite="strict")
    return {"authenticated": False}
