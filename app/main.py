from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Depends, FastAPI  # , HTTPException, status
from fastapi.responses import FileResponse
from fastapi_docshield import DocShield
from redis_fastapi import AsyncRedisDep, FastAPIRedis

# Sqlalchemy imports
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import engine, get_db  # , init_db

# from app.core.redis import RedisManager, get_redis
from app.logger import logger
from app.routers import auth
from app.routers.user import router as user_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Test connection on startup
    try:
        # # Startup
        # # Redis
        # redis_client = await get_redis()
        # await redis_client.ping()
        # logger.info("Redis connection successful")

        # Postgresql
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1;"))
            logger.info("Database connection successful")
        """
        # uncomment me and related imports to create table in database,
        # only for first time, after that comment me to avoid dropping tables
        """
        # await init_db()
        # logger.info("Database startup checks completed successfully.")
    except Exception as e:
        logger.error(f"Database connection failed: {e}")
        raise

    yield

    # # Shutdown
    # if RedisManager.pool:
    #     await RedisManager.pool.disconnect()
    #     logger.info("Redis connection pool closed")

    # Clean up connection pool on shutdown
    await engine.dispose()
    logger.info("Database connection pool closed")


app = FastAPI(
    title="Fast API's project with new mechanism",
    lifespan=lifespan,
    root_path="/webservice",
    docs_url="/webservice/docs",
    redoc_url=None,
    openapi_url="/webservice/openapi.json",
    # makes curl show /webservice/...
    servers=[{"url": "/webservice"}],
)

# Wraps the existing lifespan to manage the Redis connection pool
FastAPIRedis(app).lifespan()


# Include the created routers
app.include_router(user_router)
app.include_router(auth.router)

# Add protection to docs with multiple users
DocShield(
    app=app,
    credentials={
        "admin": settings.DOCSHIELD_ADMIN_PASS,
        "developer": settings.DOCSHIELD_DEVELOPER_PASS,
    },
)


@app.get("/")
def root():
    logger.info("Hi, Welcome to FastAPI application")
    return {"message": "Hello World"}


favicon_path = r"app/static/favicon.ico"  # Adjust path to file


@app.get("/favicon.ico", include_in_schema=False)
async def favicon():
    return FileResponse(favicon_path)


@app.get("/health/db", include_in_schema=False)
async def db_health_check(db: Annotated[AsyncSession, Depends(get_db)]):
    """
    Endpoint to test DB session checkout via get_db dependency
    """
    try:
        stmt = select(
            func.current_database().label("database"),
            func.version().label("database_version"),
        )

        result = await db.execute(stmt)
        # convert result to a dict mapping
        db_info = result.mappings().first()

        return {
            "status": "online",
            "database": db_info["database"],
            "postgres_version": db_info["database_version"],
        }

        # result = await db.execute(text("SELECT current_database(), version();"))
        # db_info = result.fetchone()
        # return {
        #     "status": "online",
        #     "database": db_info[0],
        #     "postgres_version": db_info[1]
        # }

    except Exception as e:
        logger.error(f"Database health check failed: {e}")
        raise


@app.get("/health/redis", include_in_schema=False)
async def redis_health_check(redis: AsyncRedisDep):
    pong = await redis.ping()
    return {"status": "online" if pong else "offline"}
