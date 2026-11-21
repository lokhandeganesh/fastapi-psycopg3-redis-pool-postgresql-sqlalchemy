import json
from collections.abc import Mapping
from typing import Annotated, Any

from fastapi import Depends
from fastapi.encoders import jsonable_encoder
from redis_fastapi import AsyncRedisDep, CacheBackend


class FastAPIJsonCoder:
    @staticmethod
    def encode(value: Any) -> str:
        # Handle SQLAlchemy RowMapping directly if someone forgets dict(row)
        if isinstance(value, Mapping) and not isinstance(value, dict):
            value = dict(value)
        return json.dumps(jsonable_encoder(value))

    @staticmethod
    def decode(value: str) -> Any:
        return json.loads(value)


async def get_smart_cache(redis: AsyncRedisDep) -> CacheBackend:
    return CacheBackend(redis, coder=FastAPIJsonCoder())


SmartCacheDep = Annotated[CacheBackend, Depends(get_smart_cache)]
