from collections.abc import AsyncIterator
from math import ceil

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from app.core.config import get_settings

settings = get_settings()
engine = create_async_engine(
    settings.database_url,
    pool_pre_ping=True,
    pool_timeout=settings.readiness_timeout_seconds,
    connect_args={
        "connect_timeout": max(2, ceil(settings.readiness_timeout_seconds)),
        "options": f"-c statement_timeout={int(settings.readiness_timeout_seconds * 1000)}",
    },
    hide_parameters=True,
)
SessionFactory = async_sessionmaker(engine, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


async def get_session() -> AsyncIterator[AsyncSession]:
    """Request-scoped session; callers explicitly commit successful writes."""
    async with SessionFactory() as session:
        yield session
