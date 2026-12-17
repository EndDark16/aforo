"""Password hashing, JWT access tokens and opaque refresh tokens."""

from __future__ import annotations

import hashlib
import secrets
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Literal

import jwt
from pwdlib import PasswordHash
from pwdlib.hashers.argon2 import Argon2Hasher

from app.core.errors import AppError

Role = Literal["owner", "coach", "client"]

ACCESS_TOKEN_TTL = timedelta(minutes=15)
REFRESH_TOKEN_TTL = timedelta(days=14)
MIN_PASSWORD_LENGTH = 10
_ALGORITHM = "HS256"

_hasher = PasswordHash((Argon2Hasher(),))
# A valid hash used to equalise timing when the email does not exist.
_DUMMY_HASH = _hasher.hash("timing-equaliser-password")


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str | None) -> bool:
    if password_hash is None:
        _hasher.verify(password, _DUMMY_HASH)
        return False
    return _hasher.verify(password, password_hash)


def generate_temporary_password() -> str:
    return secrets.token_urlsafe(9)  # 12 characters


@dataclass(frozen=True, slots=True)
class Principal:
    user_id: uuid.UUID
    studio_id: uuid.UUID
    role: Role
    must_change_password: bool = False


def create_access_token(principal: Principal, secret: str, now: datetime) -> str:
    payload = {
        "sub": str(principal.user_id),
        "studio_id": str(principal.studio_id),
        "role": principal.role,
        "pwd": principal.must_change_password,
        "jti": uuid.uuid4().hex,
        "iat": int(now.timestamp()),
        "exp": int((now + ACCESS_TOKEN_TTL).timestamp()),
    }
    return jwt.encode(payload, secret, algorithm=_ALGORITHM)


def decode_access_token(token: str, secret: str, now: datetime) -> Principal:
    try:
        payload = jwt.decode(
            token,
            secret,
            algorithms=[_ALGORITHM],
            options={"require": ["sub", "studio_id", "role", "exp", "jti"], "verify_exp": False},
        )
    except jwt.PyJWTError as exc:
        raise AppError("UNAUTHENTICATED", "Invalid access token") from exc
    # Expiry is checked against the injected clock instead of the wall clock.
    if int(payload["exp"]) <= int(now.timestamp()):
        raise AppError("UNAUTHENTICATED", "Access token expired")
    role = payload["role"]
    if role not in ("owner", "coach", "client"):
        raise AppError("UNAUTHENTICATED", "Invalid access token")
    try:
        return Principal(
            user_id=uuid.UUID(payload["sub"]),
            studio_id=uuid.UUID(payload["studio_id"]),
            role=role,
            must_change_password=bool(payload.get("pwd", False)),
        )
    except ValueError as exc:
        raise AppError("UNAUTHENTICATED", "Invalid access token") from exc


def new_refresh_token() -> str:
    return secrets.token_urlsafe(48)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()
