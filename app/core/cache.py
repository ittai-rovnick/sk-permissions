import redis.asyncio as redis
import os
from typing import Optional, Set
from uuid import UUID

class CacheClient:
    """Manages Redis connection and caching operations"""

    _redis: Optional[redis.Redis] = None

    @classmethod
    async def init(cls):
        """Initialize Redis connection"""
        redis_url = os.getenv("REDIS_URL", "redis://localhost:6379")
        cls._redis = await redis.from_url(
            redis_url,
            encoding="utf8",
            decode_responses=True,
        )

    @classmethod
    async def close(cls):
        """Close Redis connection"""
        if cls._redis:
            await cls._redis.close()

    @classmethod
    def get_redis(cls) -> redis.Redis:
        """Get Redis client"""
        if cls._redis is None:
            raise RuntimeError("Redis not initialized")
        return cls._redis

    @classmethod
    async def get(cls, key: str) -> Optional[str]:
        """Get value from cache"""
        return await cls._redis.get(key)

    @classmethod
    async def set(cls, key: str, value: str, ttl: int = 300):
        """Set value in cache with TTL"""
        await cls._redis.setex(key, ttl, value)

    @classmethod
    async def delete(cls, key: str):
        """Delete a key"""
        await cls._redis.delete(key)

    @classmethod
    async def tag_key(cls, tag: str, key: str):
        """Associate a key with a tag for group invalidation"""
        tag_set = f"tag:{tag}"
        await cls._redis.sadd(tag_set, key)

    @classmethod
    async def invalidate_by_tag(cls, tag: str):
        """Invalidate all keys with a given tag"""
        tag_set = f"tag:{tag}"
        keys = await cls._redis.smembers(tag_set)
        if keys:
            await cls._redis.delete(*keys)
        await cls._redis.delete(tag_set)

    @classmethod
    async def invalidate_users(
        cls,
        user_ids: Set[UUID],
        resource_id: UUID = None,
        workspace_id: UUID = None,
    ):
        """Invalidate cache for specific users"""
        keys_to_delete = []

        for user_id in user_ids:
            # Invalidate permission cache
            pattern = f"perm:{user_id}:*"
            keys = await cls._redis.keys(pattern)
            keys_to_delete.extend(keys)

            # Invalidate visible tree cache
            if workspace_id:
                visible_key = f"visible:{user_id}:{workspace_id}"
                keys_to_delete.append(visible_key)

        if keys_to_delete:
            await cls._redis.delete(*keys_to_delete)

    @classmethod
    async def get_or_compute(cls, key: str, compute_fn, ttl: int = 300):
        """Get from cache or compute and cache"""
        cached = await cls.get(key)
        if cached is not None:
            return None if cached == "__none__" else cached

        value = await compute_fn()
        await cls.set(key, value or "__none__", ttl)
        return value
