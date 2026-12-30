"""FastAPI application entry point."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import func, select
from starlette.exceptions import HTTPException as StarletteHTTPException

from .api.v1 import admin, after_sales, audit, auth, chat, knowledge, orders, portal, rules, tickets
from .core.config import settings
from .core.db import SessionLocal, init_db
from .models import User
from .seed import seed_database

logger = logging.getLogger("chengzhou")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


def _ensure_seeded() -> None:
    """First run on a fresh checkout: create the schema and load seed data."""
    init_db()
    with SessionLocal() as db:
        users = db.scalar(select(func.count()).select_from(User)) or 0
        if users == 0:
            logger.info("Empty database detected, seeding demo data ...")
            counts = seed_database(db, embed=settings.llm_ready, reset_schema=False)
            logger.info("Seed complete: %s", {k: counts[k] for k in ("orders", "tickets", "documents", "users")})


@asynccontextmanager
async def lifespan(_app: FastAPI):
    _ensure_seeded()
    yield


def create_app() -> FastAPI:
    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description="澄舟售后 · 电商售后客服 Agent 后端（FastAPI + SQLite + qwen4-max）",
        docs_url="/docs",
        openapi_url="/openapi.json",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.exception_handler(StarletteHTTPException)
    async def http_exception_handler(_request: Request, exc: StarletteHTTPException) -> JSONResponse:
        detail = exc.detail
        if isinstance(detail, dict) and "code" in detail and "message" in detail:
            error = {"code": str(detail["code"]), "message": str(detail["message"])}
        else:
            error = {"code": "http_error", "message": str(detail)}
        return JSONResponse(status_code=exc.status_code, content={"error": error}, headers=getattr(exc, "headers", None))

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(_request: Request, exc: RequestValidationError) -> JSONResponse:
        errors = exc.errors()
        first = errors[0] if errors else {}
        location = ".".join(str(part) for part in first.get("loc", []) if part != "body")
        message = f"请求参数不合法：{location or 'body'} {first.get('msg', '')}".strip()
        return JSONResponse(status_code=422, content={"error": {"code": "validation_error", "message": message}})

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(_request: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled error: %s", exc)
        return JSONResponse(
            status_code=500,
            content={"error": {"code": "internal_error", "message": "服务器内部错误，请稍后重试"}},
        )

    prefix = "/api/v1"
    app.include_router(auth.router, prefix=prefix)
    app.include_router(portal.router, prefix=prefix)
    app.include_router(orders.router, prefix=prefix)
    app.include_router(chat.router, prefix=prefix)
    app.include_router(after_sales.router, prefix=prefix)
    app.include_router(tickets.router, prefix=prefix)
    app.include_router(knowledge.router, prefix=prefix)
    app.include_router(rules.router, prefix=prefix)
    app.include_router(audit.router, prefix=prefix)
    app.include_router(admin.router, prefix=prefix)

    @app.get("/")
    def root() -> dict:
        return {
            "name": settings.app_name,
            "version": settings.app_version,
            "docs": "/docs",
            "health": "/api/v1/health",
        }

    return app


app = create_app()
