"""Generate a PBKDF2 administrator hash and random session secret for deployment."""
from getpass import getpass
import secrets
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "deep-learning"))
from security import hash_password


def main() -> None:
    password = getpass("Admin password (at least 12 characters): ")
    confirm = getpass("Confirm password: ")
    if password != confirm:
        raise SystemExit("Passwords did not match.")
    try:
        password_hash = hash_password(password)
    except ValueError as error:
        raise SystemExit(str(error)) from error
    print("ADMIN_PASSWORD_HASH=" + password_hash)
    print("SESSION_SECRET=" + secrets.token_urlsafe(48))
    print("Store these as Cloud Run secrets/environment variables. Do not commit them.")


if __name__ == "__main__":
    main()
