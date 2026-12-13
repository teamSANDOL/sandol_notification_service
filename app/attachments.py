import json
from urllib.parse import urlparse

from redis.asyncio import Redis

from app.school_api import SchoolApiError, SchoolClient

SCHOOL_HOST = "www.tukorea.ac.kr"
BLOCK_SECONDS = 600
# 학교 한도는 분당 60회다. 공개된 화면에서 연타돼도 한참 아래에서 막는다.
MAX_SCHOOL_CALLS_PER_MINUTE = 20


class SchoolBlocked(Exception):
    """학교 API 가 401, 403, 429 를 준 뒤 일정 시간 호출을 멈춘 상태다."""


def is_safe_url(url: str) -> bool:
    parsed = urlparse(url)
    return parsed.scheme == "https" and parsed.hostname == SCHOOL_HOST


async def get_attachments(
    client: SchoolClient, redis: Redis, prefix: str, seq: int, ttl: int
) -> list[dict]:
    cache_key = f"{prefix}:attachments:{seq}"
    cached = await redis.get(cache_key)
    if cached:
        return json.loads(cached)
    block_key = f"{prefix}:school_blocked"
    if await redis.get(block_key):
        raise SchoolBlocked
    rate_key = f"{prefix}:school_calls"
    calls = await redis.incr(rate_key)
    if calls == 1:
        await redis.expire(rate_key, 60)
    if calls > MAX_SCHOOL_CALLS_PER_MINUTE:
        raise SchoolBlocked
    try:
        files = await client.fetch_attachments(seq)
    except SchoolApiError as exc:
        if exc.fatal:
            # 학교 가이드상 이 코드들 뒤에는 재시도하지 않는다.
            await redis.set(block_key, "1", ex=BLOCK_SECONDS)
        raise
    data = [f.model_dump() for f in files if is_safe_url(f.down_path)]
    await redis.set(cache_key, json.dumps(data, ensure_ascii=False), ex=ttl)
    return data
