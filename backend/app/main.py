from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api.v1 import auth as auth_routes
from app.api.v1 import system as system_routes
from app.core.config import PROJECT_DIR, get_settings
from app.core.errors import AppError
from app.database.base import Base
from app.database.session import engine

logger = logging.getLogger("app")


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    logging.basicConfig(
        level=getattr(logging, settings.log_level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    for bucket in ("originals", "page_images", "assets", "exports"):
        settings.bucket(bucket)
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        docs_url="/api/docs" if settings.environment != "production" else None,
        redoc_url=None,
        openapi_url="/api/openapi.json" if settings.environment != "production" else None,
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=[settings.frontend_origin],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def security_middleware(request: Request, call_next):
        # CSRF: cookie-authenticated unsafe requests must come from the configured origin.
        if request.method not in {"GET", "HEAD", "OPTIONS"}:
            origin = request.headers.get("origin") or request.headers.get("referer") or ""
            if origin and not origin.startswith(settings.frontend_origin):
                return JSONResponse(
                    status_code=403,
                    content={"error": {"code": "csrf_failed", "message": "Untrusted request origin.", "details": {}}},
                )
        content_length = request.headers.get("content-length")
        if content_length and content_length.isdigit():
            hard_limit = settings.max_pdf_bytes + 20 * 1024 * 1024
            if int(content_length) > hard_limit:
                return JSONResponse(
                    status_code=413,
                    content={"error": {"code": "too_large", "message": "Request body is too large.", "details": {}}},
                )
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "same-origin")
        if request.url.path.startswith(f"{settings.api_prefix}/auth"):
            response.headers.setdefault("Cache-Control", "no-store")
        return response

    @app.exception_handler(AppError)
    async def app_error_handler(request: Request, exc: AppError):
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "error": {
                    "code": exc.code,
                    "message": exc.message,
                    "details": exc.details,
                }
            },
        )

    @app.exception_handler(RequestValidationError)
    async def validation_handler(request: Request, exc: RequestValidationError):
        errors = [
            {"field": ".".join(str(part) for part in err.get("loc", [])[1:]), "message": err.get("msg", "")}
            for err in exc.errors()[:10]
        ]
        return JSONResponse(
            status_code=422,
            content={
                "error": {
                    "code": "invalid_input",
                    "message": "Some fields are invalid.",
                    "details": {"fields": errors},
                }
            },
        )

    @app.exception_handler(StarletteHTTPException)
    async def http_error_handler(request: Request, exc: StarletteHTTPException):
        message = exc.detail if isinstance(exc.detail, str) else "Request failed."
        if exc.status_code == 404:
            message = "Resource not found."
        return JSONResponse(
            status_code=exc.status_code,
            content={"error": {"code": f"http_{exc.status_code}", "message": message, "details": {}}},
        )

    @app.exception_handler(Exception)
    async def unhandled_handler(request: Request, exc: Exception):
        logger.exception("Unhandled error on %s %s", request.method, request.url.path)
        return JSONResponse(
            status_code=500,
            content={
                "error": {
                    "code": "internal_error",
                    "message": "Something went wrong on the server.",
                    "details": {},
                }
            },
        )

    from app.api.v1 import admin as admin_routes
    from app.api.v1 import books as book_routes
    from app.api.v1 import presentations as presentation_routes

    api = settings.api_prefix
    app.include_router(system_routes.router, prefix=api)
    app.include_router(auth_routes.router, prefix=api)
    app.include_router(book_routes.router, prefix=api)
    app.include_router(presentation_routes.router, prefix=api)
    app.include_router(admin_routes.router, prefix=api)

    dist = PROJECT_DIR / "frontend" / "dist"
    if dist.exists():
        app.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")

        @app.get("/{full_path:path}", include_in_schema=False)
        async def spa(full_path: str):
            candidate = dist / full_path
            if full_path and candidate.is_file():
                return FileResponse(candidate)
            return FileResponse(dist / "index.html")

    return app


app = create_app()


def init_db() -> None:
    """Create tables for local development when Alembic has not been run yet."""
    Base.metadata.create_all(bind=engine)
