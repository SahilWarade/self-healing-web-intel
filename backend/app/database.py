"""
Database engine and session factory.

WHY async: FastAPI is async-native. Using async SQLAlchemy lets us handle many
concurrent requests without blocking on database I/O. The sessionmaker creates
a new session per request (dependency injection via get_db).

WHY create_all at startup: For SQLite dev, this is the simplest approach.
Alembic handles migrations for PostgreSQL production.
"""

from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker
from app.config import get_settings

settings = get_settings()

# Create async engine — SQLite for dev, PostgreSQL for prod
# echo=True logs all SQL in development for debugging
engine = create_async_engine(
    settings.database_url,
    echo=(settings.app_env == "development"),
)

# Session factory — each request gets its own session
async_session = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


async def get_db():
    """
    FastAPI dependency that yields a database session.
    The session auto-closes when the request completes.
    """
    async with async_session() as session:
        try:
            yield session
        finally:
            await session.close()


async def init_db():
    """Create all tables on startup (dev convenience). Alembic for production."""
    from app.models import Base
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
