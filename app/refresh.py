import asyncio
import logging

import httpx
from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.attachments import BLOCK_SECONDS
from app.backfill import MAX_DAYS, start_date
from app.notices import save_new
from app.school_api import SchoolApiError, SchoolClient

REFRESH_TTL_SECONDS = 180
log = logging.getLogger(__name__)


async def refresh_notices(
    client: SchoolClient, session: AsyncSession, redis: Redis, prefix: str
) -> str:
    freshness_key = f"{prefix}:notices_refresh"
    blocked_key = f"{prefix}:notices_refresh_blocked"
    school_blocked_key = f"{prefix}:school_blocked"

    try:
        if await redis.get(freshness_key) == b"fresh":
            return "cached"
        async with redis.lock(
            f"{freshness_key}:lock", timeout=25, blocking_timeout=15
        ):
            if await redis.get(blocked_key) or await redis.get(school_blocked_key):
                return "blocked"
            if previous := await redis.get(freshness_key):
                return "cached" if previous == b"fresh" else "unavailable"

            # Keep the cooldown even when a failed request cannot populate the database.
            await redis.set(freshness_key, "attempted", ex=REFRESH_TTL_SECONDS)
            try:
                async with asyncio.timeout(15):
                    items = await client.fetch_contents(start_date(MAX_DAYS))
                    await save_new(session, items, refresh_existing=True)
            except SchoolApiError as error:
                log.warning("notice refresh school status=%s", error.status)
                if error.fatal:
                    await redis.set(blocked_key, "1")
                    await redis.set(school_blocked_key, "1", ex=BLOCK_SECONDS)
                    return "blocked"
                return "unavailable"
            except (
                httpx.HTTPError,
                KeyError,
                TypeError,
                ValueError,
                TimeoutError,
                SQLAlchemyError,
            ) as error:
                log.warning("notice refresh failed: %s", type(error).__name__)
                return "unavailable"

            await redis.set(freshness_key, "fresh", ex=REFRESH_TTL_SECONDS)
            return "refreshed"
    except RedisError as error:
        log.warning("notice refresh cache unavailable: %s", type(error).__name__)
        return "unavailable"
