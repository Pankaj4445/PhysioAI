from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.core.config import settings

config = settings()
engine = create_async_engine(
    config.database_url,
    pool_size=config.db_pool_size,
    max_overflow=config.db_max_overflow,
    pool_pre_ping=True,
)
sessions = async_sessionmaker(engine, expire_on_commit=False)
redis = Redis.from_url(config.redis_url, decode_responses=True)


async def database():
    async with sessions() as session:
        yield session
