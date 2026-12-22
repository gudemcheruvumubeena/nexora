"""Password hashing and signed JWT helpers."""

from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt


def hash_password(password: str) -> str:
    """Hash a password with bcrypt."""
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("ascii")


def verify_password(password: str, password_hash: str) -> bool:
    """Compare a candidate password against its bcrypt hash."""
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("ascii"))
    except (ValueError, TypeError):
        return False


def _jwt_secret() -> str:
    secret = os.getenv("JWT_SECRET", "")
    if not secret:
        raise RuntimeError("JWT_SECRET is required. Set it in your .env file.")
    return secret


def create_access_token(user_id: int, username: str, expires_minutes: int = 60) -> str:
    """Create a short-lived access token."""
    now = datetime.now(timezone.utc)
    return jwt.encode(
        {"sub": str(user_id), "username": username, "iat": now,
         "exp": now + timedelta(minutes=expires_minutes)},
        _jwt_secret(),
        algorithm="HS256",
    )


def decode_access_token(token: str) -> dict[str, object]:
    """Validate an access token and return its claims."""
    return jwt.decode(token, _jwt_secret(), algorithms=["HS256"])
