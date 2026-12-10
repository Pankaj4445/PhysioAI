from typing import Annotated
from uuid import UUID

from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import decode_access
from app.db.session import database, redis
from app.models import RefreshSession, User
from app.repositories.base import AssignmentRepository

DB = Annotated[AsyncSession, Depends(database)]
bearer = HTTPBearer(auto_error=False)


async def current_user(
    db: DB, credential: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]
) -> User:
    if credential is None:
        raise HTTPException(401, "Sign in to continue")
    user_id, access_id = decode_access(credential.credentials)
    if await redis.exists(f"revoked:{access_id}"):
        raise HTTPException(401, "Session ended")
    session = await db.scalar(
        select(RefreshSession.id).where(RefreshSession.access_id == access_id)
    )
    user = await db.get(User, user_id)
    if session is None or user is None:
        raise HTTPException(401, "Session ended")
    return user


Actor = Annotated[User, Depends(current_user)]


async def doctor(actor: Actor) -> User:
    if actor.role != "DOCTOR":
        raise HTTPException(403, "Doctor access required")
    return actor


async def patient(actor: Actor) -> User:
    if actor.role != "PATIENT":
        raise HTTPException(403, "Patient access required")
    return actor


Doctor = Annotated[User, Depends(doctor)]
Patient = Annotated[User, Depends(patient)]


async def scoped_patient(db: AsyncSession, actor: User, patient_id: UUID) -> User:
    if actor.role == "PATIENT" and actor.id == patient_id:
        return actor
    if actor.role == "DOCTOR" and await AssignmentRepository(db).linked(actor.id, patient_id):
        user = await db.get(User, patient_id)
        if user is not None and user.role == "PATIENT":
            return user
    raise HTTPException(404, "Patient not found")


async def rate_limit(request: Request, bucket: str, limit: int, identity: str | None = None):
    client = request.client.host if request.client else "unknown"
    key = f"rate:{bucket}:{identity or client}"
    count = await redis.eval(
        "local n = redis.call('INCR', KEYS[1]); "
        "if n == 1 then redis.call('EXPIRE', KEYS[1], 60) end; return n",
        1,
        key,
    )
    if count > limit:
        raise HTTPException(429, "Too many requests", headers={"Retry-After": "60"})
