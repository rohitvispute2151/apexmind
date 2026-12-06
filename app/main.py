import time
import uuid
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException, Request, status
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.routes.router import v1_router
from app.api.schemas.research import HealthResponse
from app.core.config import get_settings
from app.core.logging import configure_logging, get_logger
from app.db.session import engine, get_db

settings = get_settings()
configure_logging(settings.env)
logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    async with engine.connect() as con:
        await con.execute(text("SELECT 1"))
    logger.info("Database connection verified on startup")
    yield
    await engine.dispose()
    logger.info("Database engine disposed on shutdown")


def create_app() -> FastAPI:
    application = FastAPI(title="Apexmind", lifespan=lifespan)

    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_allow_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=[
            "Content-Type",
            "Authorization",
            "X-CSRF-Token",
            "X-Request-ID",
            "Idempotency-Key",
        ],
    )

    @application.middleware("http")
    async def log_requests(request: Request, call_next):
        request_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
        start = time.perf_counter()
        response = await call_next(request)
        duration_ms = round((time.perf_counter() - start) * 1000, 2)
        response.headers["X-Request-ID"] = request_id
        logger.info(
            "HTTP request completed",
            extra={
                "request_id": request_id,
                "method": request.method,
                "path": request.url.path,
                "status_code": response.status_code,
                "duration_ms": duration_ms,
            },
        )
        return response

    application.include_router(v1_router)

    @application.get("/health", response_model=HealthResponse, tags=["health"])
    async def health_check(session: AsyncSession = Depends(get_db)) -> HealthResponse:
        try:
            await session.execute(text("SELECT 1"))
        except Exception as exc:
            logger.exception("Database health check failed")
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Database unavailable",
            ) from exc
        return HealthResponse(status="ok", database="connected")

    return application


app = create_app()
