"""Small standard-library session/authentication helpers for the API."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import time


PBKDF2_ITERATIONS = 310_000
SESSION_TTL_SECONDS = 12 * 60 * 60


def hash_password(password: str, *, salt: bytes | None = None, iterations: int = PBKDF2_ITERATIONS) -> str:
    if len(password) < 12:
        raise ValueError("Choose a password with at least 12 characters.")
    salt = salt or secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    return f"pbkdf2_sha256${iterations}${salt.hex()}${digest.hex()}"


def verify_password(password: str, encoded: str) -> bool:
    try:
        scheme, rounds, salt_hex, digest_hex = encoded.split("$", 3)
        if scheme != "pbkdf2_sha256":
            return False
        iterations = int(rounds)
        if not 100_000 <= iterations <= 2_000_000:
            return False
        expected = bytes.fromhex(digest_hex)
        actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt_hex), iterations)
        return hmac.compare_digest(actual, expected)
    except (ValueError, TypeError):
        return False


def create_session(username: str, secret: str, *, now: int | None = None) -> str:
    if len(secret.encode("utf-8")) < 32:
        raise ValueError("SESSION_SECRET must contain at least 32 bytes.")
    current = now if now is not None else int(time.time())
    payload = json.dumps({"sub": username, "exp": current + SESSION_TTL_SECONDS}, separators=(",", ":")).encode()
    body = base64.urlsafe_b64encode(payload).rstrip(b"=")
    signature = hmac.new(secret.encode("utf-8"), body, hashlib.sha256).digest()
    return body.decode("ascii") + "." + base64.urlsafe_b64encode(signature).rstrip(b"=").decode("ascii")


def verify_session(token: str | None, secret: str, *, now: int | None = None) -> str | None:
    if not token or len(token) > 2048 or len(secret.encode("utf-8")) < 32:
        return None
    try:
        body_text, signature_text = token.split(".", 1)
        body = body_text.encode("ascii")
        padding = "=" * (-len(signature_text) % 4)
        supplied_signature = base64.urlsafe_b64decode(signature_text + padding)
        expected = hmac.new(secret.encode("utf-8"), body, hashlib.sha256).digest()
        if not hmac.compare_digest(supplied_signature, expected):
            return None
        payload_padding = "=" * (-len(body_text) % 4)
        payload = json.loads(base64.urlsafe_b64decode(body_text + payload_padding))
        current = now if now is not None else int(time.time())
        if int(payload["exp"]) <= current:
            return None
        subject = payload.get("sub")
        return subject if isinstance(subject, str) and subject else None
    except (ValueError, TypeError, KeyError, json.JSONDecodeError):
        return None


class WindowRateLimiter:
    """Bounded-process sliding counter for low-volume login/API abuse control."""
    def __init__(self, limit: int, window_seconds: int):
        self.limit = limit
        self.window_seconds = window_seconds
        self._buckets: dict[str, list[float]] = {}

    def allow(self, key: str, *, now: float | None = None) -> bool:
        current = now if now is not None else time.monotonic()
        threshold = current - self.window_seconds
        events = [t for t in self._buckets.get(key, []) if t > threshold]
        if len(events) >= self.limit:
            self._buckets[key] = events
            return False
        events.append(current)
        self._buckets[key] = events
        if len(self._buckets) > 10_000:
            self._buckets = {k: [t for t in v if t > threshold] for k, v in self._buckets.items() if any(t > threshold for t in v)}
        return True
