import asyncpg
import os
from typing import Optional

class DatabasePool:
    """Manages PostgreSQL connection pool"""

    _pool: Optional[asyncpg.Pool] = None

    @classmethod
    async def init(cls):
        """Initialize database connection pool"""
        db_url = os.getenv(
            "DATABASE_URL",
            "postgresql://user:password@localhost/permission_service"
        )
        cls._pool = await asyncpg.create_pool(
            db_url,
            min_size=5,
            max_size=20,
            command_timeout=60,
        )
        await cls._pool.execute("SET application_name = 'permission_service'")

    @classmethod
    async def close(cls):
        """Close database connection pool"""
        if cls._pool:
            await cls._pool.close()

    @classmethod
    def get_pool(cls) -> asyncpg.Pool:
        """Get the connection pool"""
        if cls._pool is None:
            raise RuntimeError("Database pool not initialized")
        return cls._pool

    @classmethod
    async def execute(cls, query: str, *args):
        """Execute a query that returns no rows"""
        async with cls._pool.acquire() as conn:
            return await conn.execute(query, *args)

    @classmethod
    async def fetch(cls, query: str, *args):
        """Fetch multiple rows"""
        async with cls._pool.acquire() as conn:
            return await conn.fetch(query, *args)

    @classmethod
    async def fetchrow(cls, query: str, *args):
        """Fetch a single row"""
        async with cls._pool.acquire() as conn:
            return await conn.fetchrow(query, *args)

    @classmethod
    async def fetchval(cls, query: str, *args):
        """Fetch a single value"""
        async with cls._pool.acquire() as conn:
            return await conn.fetchval(query, *args)

    @classmethod
    async def transaction(cls):
        """Get a transaction context"""
        return cls._pool.acquire()
