import json
import logging
import time
from contextlib import asynccontextmanager
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from starlette.exceptions import HTTPException

from app.api.v1.routers import (
    appointments,
    auth,
    chat,
    inbox,
    knowledge,
    profiles,
    progress,
    treatment,
)
from app.core.config import settings
from app.db.session import engine, redis, sessions

logging.basicConfig(level=logging.INFO, format="%(message)s")
logger = logging.getLogger("physio.http")


@asynccontextmanager
async def lifespan(app: FastAPI):
    yield
    await redis.aclose()
    await engine.dispose()


app = FastAPI(
    title="PhysioAI",
    version="0.1.0",
    lifespan=lifespan,
    docs_url="/api/docs",
    openapi_url="/api/openapi.json",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings().cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)
for module in (auth, profiles, appointments, treatment, progress, knowledge, chat, inbox):
    app.include_router(module.router, prefix="/api/v1")


@app.middleware("http")
async def request_id(request: Request, call_next):
    request.state.id = str(uuid4())
    started = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception as error:
        logger.error(
            json.dumps(
                {
                    "event": "uncaught_error",
                    "id": request.state.id,
                    "exception": type(error).__name__,
                }
            )
        )
        response = problem(request, 500, "An unexpected error occurred")
    response.headers["X-Request-ID"] = request.state.id
    logger.info(
        json.dumps(
            {
                "event": "http",
                "id": request.state.id,
                "method": request.method,
                "status": response.status_code,
                "ms": round((time.perf_counter() - started) * 1000),
            }
        )
    )
    return response


def problem(request, status, detail, headers=None, **fields):
    return JSONResponse(
        {
            "type": "about:blank",
            "title": "Request failed",
            "status": status,
            "detail": detail,
            "request_id": request.state.id,
            **fields,
        },
        status_code=status,
        media_type="application/problem+json",
        headers=headers,
    )


@app.exception_handler(HTTPException)
async def http_error(request: Request, error: HTTPException):
    return problem(request, error.status_code, error.detail, error.headers)


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, error: RequestValidationError):
    return problem(
        request,
        422,
        "Check the submitted fields",
        errors=[
            {"field": ".".join(map(str, item["loc"])), "message": item["msg"]}
            for item in error.errors()
        ],
    )


@app.get("/api/health")
async def health():
    async with sessions() as db:
        await db.execute(text("SELECT 1"))
    await redis.ping()
    return {"status": "ok"}
