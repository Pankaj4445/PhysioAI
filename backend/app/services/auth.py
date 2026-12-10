from datetime import UTC, datetime
from secrets import compare_digest

from anyio import to_thread
from fastapi import HTTPException
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.security import digest, hasher, new_session, verify_password
from app.models import RefreshSession, User
from app.schemas import Login, Register

DUMMY_HASH = hasher.hash("invalid-login-constant")


class AuthService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def issue(self, user: User):
        access, refresh, access_id, expiry = new_session(user.id)
        self.db.add(
            RefreshSession(
                user_id=user.id, digest=digest(refresh), access_id=access_id, expires_at=expiry
            )
        )
        await self.db.commit()
        return access, refresh

    async def register(self, data: Register):
        code = settings().doctor_registration_code
        if data.role == "DOCTOR" and (
            (settings().environment == "production" and not code)
            or (code and not compare_digest(code.encode(), data.registration_code.encode()))
        ):
            raise HTTPException(403, "Doctor registration requires a valid invitation code")
        password_hash = await to_thread.run_sync(hasher.hash, data.password)
        user = User(
            email=data.email.lower(), name=data.name, role=data.role, password_hash=password_hash
        )
        self.db.add(user)
        try:
            await self.db.flush()
            return await self.issue(user)
        except IntegrityError as error:
            await self.db.rollback()
            raise HTTPException(409, "Email is already registered") from error

    async def login(self, data: Login):
        user = await self.db.scalar(
            select(User).where(User.email == data.email.lower()).with_for_update()
        )
        valid = await to_thread.run_sync(
            verify_password, user.password_hash if user else DUMMY_HASH, data.password
        )
        if user is None or not valid:
            raise HTTPException(401, "Invalid email or password")
        return await self.issue(user)

    async def refresh(self, token: str):
        candidate = await self.db.scalar(
            select(RefreshSession).where(RefreshSession.digest == digest(token))
        )
        if candidate is None:
            raise HTTPException(401, "Refresh session expired")
        user = await self.db.scalar(
            select(User).where(User.id == candidate.user_id).with_for_update()
        )
        session = await self.db.scalar(
            select(RefreshSession).where(RefreshSession.digest == digest(token)).with_for_update()
        )
        if session is None or user is None or session.expires_at <= datetime.now(UTC):
            raise HTTPException(401, "Refresh session expired")
        await self.db.delete(session)
        return await self.issue(user)

    async def change_password(self, actor: User, current: str, replacement: str):
        user = await self.db.scalar(
            select(User)
            .where(User.id == actor.id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        if user is None or not await to_thread.run_sync(
            verify_password, user.password_hash, current
        ):
            raise HTTPException(403, "Current password is incorrect")
        user.password_hash = await to_thread.run_sync(hasher.hash, replacement)
        await self.db.execute(delete(RefreshSession).where(RefreshSession.user_id == user.id))
        return await self.issue(user)
