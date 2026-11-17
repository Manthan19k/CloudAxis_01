from __future__ import annotations

import time
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.dependencies import get_db_session
from app.schemas.health import DbHealthResponse, HealthResponse

router = APIRouter(tags=["health"])
settings = get_settings()


@router.get("/health", response_model=HealthResponse)
async def health_check():
    """Liveness probe returning application and environment status."""
    db_type = "sqlite" if "sqlite" in settings.database_url else "postgresql"
    return HealthResponse(
        status="ok",
        app=settings.PROJECT_NAME,
        version=settings.VERSION,
        environment=settings.environment,
        database=db_type,
    )


@router.get("/health/db", response_model=DbHealthResponse)
async def db_health_check(session: AsyncSession = Depends(get_db_session)):
    """Readiness probe verifying live database connectivity and roundtrip latency."""
    t0 = time.perf_counter()
    try:
        await session.execute(text("SELECT 1"))
        latency_ms = (time.perf_counter() - t0) * 1000.0
        dialect = session.bind.dialect.name if session.bind else "unknown"
        return DbHealthResponse(
            status="ok",
            database="connected",
            latency_ms=round(latency_ms, 2),
            dialect=dialect,
        )
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Database connectivity check failed: {exc}",
        )
