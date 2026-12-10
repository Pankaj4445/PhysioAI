from datetime import UTC, datetime, timedelta
from hashlib import sha256
from secrets import token_urlsafe
from uuid import UUID, uuid4

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from fastapi import HTTPException
from jwt import InvalidTokenError

from app.core.config import settings

hasher = PasswordHasher()
ACCESS_SECONDS = 900
REFRESH_SECONDS = 60 * 60 * 24 * 14


def verify_password(encoded: str, password: str) -> bool:
    try:
        return hasher.verify(encoded, password)
    except VerificationError:
        return False


def digest(token: str) -> str:
    return sha256(token.encode()).hexdigest()


def new_session(user_id: UUID):
    access_id = uuid4()
    now = datetime.now(UTC)
    access = jwt.encode(
        {
            "sub": str(user_id),
            "jti": str(access_id),
            "iat": now,
            "exp": now + timedelta(seconds=ACCESS_SECONDS),
            "iss": "physio-ai",
        },
        settings().jwt_secret,
        algorithm="HS256",
    )
    refresh = token_urlsafe(48)
    return access, refresh, access_id, now + timedelta(seconds=REFRESH_SECONDS)


def decode_access(token: str) -> tuple[UUID, UUID]:
    try:
        claims = jwt.decode(token, settings().jwt_secret, algorithms=["HS256"], issuer="physio-ai")
        return UUID(claims["sub"]), UUID(claims["jti"])
    except (InvalidTokenError, KeyError, TypeError, ValueError) as error:
        raise HTTPException(401, "Invalid or expired session") from error
