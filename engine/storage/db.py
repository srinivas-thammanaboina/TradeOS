"""
Database connection pool and migration runner for TradeOS.
"""

import logging
from pathlib import Path

import asyncpg

logger = logging.getLogger(__name__)

_pool: asyncpg.Pool | None = None
MIGRATIONS_DIR = Path(__file__).parent / "migrations"


async def init_pool() -> asyncpg.Pool:
    """Initialize the asyncpg connection pool."""
    global _pool
    import os
    _pool = await asyncpg.create_pool(
        host=os.environ["POSTGRES_HOST"],
        port=int(os.environ["POSTGRES_PORT"]),
        database=os.environ["POSTGRES_DB"],
        user=os.environ["POSTGRES_USER"],
        password=os.environ["POSTGRES_PASSWORD"],
        min_size=2,
        max_size=10,
    )
    logger.info("Postgres connection pool initialized")
    return _pool


async def get_pool() -> asyncpg.Pool:
    """Get the current pool. Raises if not initialized."""
    if _pool is None:
        raise RuntimeError("Database pool not initialized. Call init_pool() first.")
    return _pool


async def run_migrations() -> None:
    """Run all SQL migrations in order. Idempotent."""
    pool = await get_pool()
    async with pool.acquire() as conn:
        await conn.execute("""
            CREATE TABLE IF NOT EXISTS _migrations (
                filename TEXT PRIMARY KEY,
                applied_at TIMESTAMPTZ DEFAULT NOW()
            )
        """)
        applied = {row["filename"] for row in await conn.fetch("SELECT filename FROM _migrations")}

    migration_files = sorted(MIGRATIONS_DIR.glob("*.sql"))
    for mf in migration_files:
        if mf.name in applied:
            logger.debug("Migration already applied: %s", mf.name)
            continue
        logger.info("Applying migration: %s", mf.name)
        sql = mf.read_text()
        async with pool.acquire() as conn:
            async with conn.transaction():
                await conn.execute(sql)
                await conn.execute(
                    "INSERT INTO _migrations (filename) VALUES ($1)", mf.name
                )
        logger.info("Migration applied: %s", mf.name)


async def close_pool() -> None:
    """Close the connection pool."""
    global _pool
    if _pool:
        await _pool.close()
        _pool = None
        logger.info("Postgres connection pool closed")
