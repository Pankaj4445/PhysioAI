from typing import Annotated

from fastapi import APIRouter, Cookie, Request, Response
from sqlalchemy import delete, or_

from app.api.v1.dependencies import DB, Actor, bearer, rate_limit
from app.core.config import settings
from app.core.security import ACCESS_SECONDS, REFRESH_SECONDS, decode_access, digest
from app.db.session import redis
from app.models import RefreshSession, User
from app.schemas import ChangePassword, Login, Register, UserView
from app.services.auth import AuthService

router = APIRouter(prefix="/auth", tags=["Authentication"])
COOKIE = "physio_refresh"
COOKIE_PATH = "/api/v1/auth"


def user_view(user: User) -> UserView:
    return UserView(
        id=user.id, name=user.name, email=user.email, role=user.role, profile=user.profile
    )


def token_response(response: Response, tokens: tuple[str, str]):
    access, refresh = tokens
    response.set_cookie(
        COOKIE,
        refresh,
        max_age=REFRESH_SECONDS,
        path=COOKIE_PATH,
        httponly=True,
        secure=settings().cookie_secure,
        samesite="strict",
    )
    response.headers["Cache-Control"] = "no-store"
    return {"access_token": access, "token_type": "bearer"}


@router.post("/register", status_code=201)
async def register(data: Register, request: Request, response: Response, db: DB):
    await rate_limit(request, "auth", 30)
    return token_response(response, await AuthService(db).register(data))


@router.post("/login")
async def login(data: Login, request: Request, response: Response, db: DB):
    await rate_limit(request, "auth", 30)
    return token_response(response, await AuthService(db).login(data))


@router.post("/refresh")
async def refresh(
    request: Request,
    response: Response,
    db: DB,
    physio_refresh: Annotated[str, Cookie(max_length=128)] = "",
):
    await rate_limit(request, "refresh", 120)
    return token_response(response, await AuthService(db).refresh(physio_refresh))


@router.get("/me", response_model=UserView)
async def me(actor: Actor):
    return user_view(actor)


@router.post("/logout", status_code=204)
async def logout(
    request: Request,
    response: Response,
    db: DB,
    physio_refresh: Annotated[str, Cookie(max_length=128)] = "",
):
    filters = [RefreshSession.digest == digest(physio_refresh)]
    credentials = await bearer(request)
    if credentials is not None:
        from fastapi import HTTPException

        try:
            _, access_id = decode_access(credentials.credentials)
        except HTTPException:
            pass
        else:
            filters.append(RefreshSession.access_id == access_id)
            await redis.set(f"revoked:{access_id}", "1", ex=ACCESS_SECONDS)
    await db.execute(delete(RefreshSession).where(or_(*filters)))
    await db.commit()
    response.delete_cookie(
        COOKIE, path=COOKIE_PATH, secure=settings().cookie_secure, httponly=True, samesite="strict"
    )


@router.post("/password")
async def change_password(data: ChangePassword, actor: Actor, response: Response, db: DB):
    return token_response(
        response,
        await AuthService(db).change_password(
            actor,
            data.current_password,
            data.new_password,
        ),
    )
