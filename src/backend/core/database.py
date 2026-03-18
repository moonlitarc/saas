"""
Database engine, session management, and tenant schema helpers.
Schema-per-tenant architecture using PostgreSQL search_path.
"""
import logging
from contextlib import asynccontextmanager
from typing import AsyncGenerator

from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase

from core.config import get_settings

logger = logging.getLogger("moonlit.database")
settings = get_settings()

# Convert sync URL to async (replace postgresql:// with postgresql+asyncpg://)
_async_url = settings.DATABASE_URL.replace("postgresql://", "postgresql+asyncpg://")

engine_kwargs = {
    "echo": settings.DEBUG,
}

if "sqlite" not in _async_url:
    engine_kwargs.update({
        "pool_size": settings.DB_POOL_SIZE,
        "max_overflow": settings.DB_MAX_OVERFLOW,
        "pool_timeout": settings.DB_POOL_TIMEOUT,
        "pool_pre_ping": True,
    })

engine: AsyncEngine = create_async_engine(_async_url, **engine_kwargs)

async_session_factory = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


class Base(DeclarativeBase):
    """Base class for all SQLAlchemy models."""
    pass


async def get_master_session() -> AsyncGenerator[AsyncSession, None]:
    """Yield a session connected to the master (public) schema."""
    async with async_session_factory() as session:
        if "sqlite" not in _async_url:
            await session.execute(text("SET search_path TO public"))
        try:
            yield session
        finally:
            await session.close()


@asynccontextmanager
async def get_tenant_session(schema_name: str) -> AsyncGenerator[AsyncSession, None]:
    """
    Yield a session with search_path set to the given tenant schema.
    Falls back to public schema for shared tables.
    """
    async with async_session_factory() as session:
        if "sqlite" not in _async_url:
            await session.execute(
                text(f"SET search_path TO {schema_name}, public")
            )
        try:
            yield session
        except Exception:
            await session.rollback()
            raise
        else:
            await session.commit()
        finally:
            await session.close()


async def create_tenant_schema(schema_name: str) -> None:
    """Create a new tenant schema and all tenant-scoped tables."""
    from models.tenant_models import TenantBase

    async with engine.begin() as conn:
        if "sqlite" not in _async_url:
            await conn.execute(text(f"CREATE SCHEMA IF NOT EXISTS {schema_name}"))
            await conn.execute(text(f"SET search_path TO {schema_name}"))
        await conn.run_sync(TenantBase.metadata.create_all)
        logger.info("Created tenant schema: %s", schema_name)


async def drop_tenant_schema(schema_name: str) -> None:
    """Drop a tenant schema and all its data. Use with extreme caution."""
    async with engine.begin() as conn:
        if "sqlite" not in _async_url:
            await conn.execute(text(f"DROP SCHEMA IF EXISTS {schema_name} CASCADE"))
        logger.warning("Dropped tenant schema: %s", schema_name)


async def init_master_db() -> None:
    """Create master (public) schema tables on startup."""
    from models.master_models import MasterBase

    async with engine.begin() as conn:
        await conn.run_sync(MasterBase.metadata.create_all)
    logger.info("Master database tables initialized")
