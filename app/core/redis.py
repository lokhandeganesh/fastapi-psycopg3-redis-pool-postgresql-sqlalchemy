import redis.asyncio as aioredis

from app.core.config import settings


class RedisManager:
    pool: aioredis.ConnectionPool | None = None

    @classmethod
    def get_pool(cls) -> aioredis.ConnectionPool:
        if cls.pool is None:
            cls.pool = aioredis.ConnectionPool.from_url(
                f"redis://:{settings.REDIS_PASSWORD}@{settings.REDIS_HOST}:{settings.REDIS_PORT}/{settings.REDIS_DB}",
                max_connections=settings.REDIS_MAX_CONNECTIONS,
                decode_responses=True,
            )
        return cls.pool


async def get_redis() -> aioredis.Redis:
    pool = RedisManager.get_pool()
    return aioredis.Redis(connection_pool=pool)
