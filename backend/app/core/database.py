"""Async SQLAlchemy engine + session factory."""
from __future__ import annotations

from collections.abc import AsyncGenerator

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from app.core.config import get_settings

settings = get_settings()

class Base(DeclarativeBase):
    pass

def normalize_async_database_url(url: str) -> str:
    """Normalize PostgreSQL URLs to asyncpg while preserving SQLite URLs."""
    clean = str(url or "")
    if "sqlite" in clean and ("./cloudaxis.db" in clean or clean.endswith("/cloudaxis.db") or clean.endswith("\\cloudaxis.db")):
        from app.core.config import DEFAULT_SQLITE_URL
        return DEFAULT_SQLITE_URL
    if clean.startswith("postgresql://"):
        return clean.replace("postgresql://", "postgresql+asyncpg://", 1)
    if clean.startswith("postgres://"):
        return clean.replace("postgres://", "postgresql+asyncpg://", 1)
    return clean


database_url = normalize_async_database_url(str(settings.database_url))

engine_kwargs = {
    "echo": settings.debug,
    "future": True,
}

if "sqlite" in database_url:
    engine_kwargs["connect_args"] = {"timeout": 30, "check_same_thread": False}
else:
    engine_kwargs.update({
        "pool_size": settings.db_pool_size,
        "max_overflow": settings.db_max_overflow,
        "pool_timeout": settings.db_pool_timeout,
        "pool_recycle": settings.db_pool_recycle,
        "pool_pre_ping": True,
    })

engine = create_async_engine(
    database_url,
    **engine_kwargs
)

async_session_maker = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False,
)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """FastAPI dependency that yields a request-scoped async session."""
    async with async_session_maker() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()