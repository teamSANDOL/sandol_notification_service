import json
from unittest.mock import AsyncMock, MagicMock

import httpx
import pytest

from app.attachments import (
    MAX_SCHOOL_CALLS_PER_MINUTE,
    SchoolBlocked,
    get_attachments,
    is_safe_url,
)
from app.school_api import SchoolApiError, SchoolClient

GOOD = "https://www.tukorea.ac.kr/bbs/tukorea/107/678/download.do"


def make_client(handler) -> SchoolClient:
    http = httpx.AsyncClient(
        base_url="http://school.test", transport=httpx.MockTransport(handler)
    )
    return SchoolClient(http, api_key="k")


def fake_redis(cached: str | None = None, blocked: bool = False) -> MagicMock:
    async def get(key: str):
        if key.endswith(":school_blocked"):
            return "1" if blocked else None
        return cached

    return MagicMock(
        get=AsyncMock(side_effect=get),
        set=AsyncMock(),
        incr=AsyncMock(return_value=1),
        expire=AsyncMock(),
    )


def test_is_safe_url_accepts_only_https_school_host() -> None:
    assert is_safe_url(GOOD)
    assert not is_safe_url("http://www.tukorea.ac.kr/a")
    assert not is_safe_url("https://evil.example.com/a")
    assert not is_safe_url("https://tukorea.ac.kr.evil.com/a")
    assert not is_safe_url("javascript:alert(1)")


async def test_cache_miss_calls_school_once_and_stores_filtered_result() -> None:
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(str(request.url))
        items = [
            {"bbs_artcl_seq": 1, "orginl_nm": "a.hwp", "down_path": GOOD},
            {"bbs_artcl_seq": 1, "orginl_nm": "x", "down_path": "https://evil.com/x"},
        ]
        return httpx.Response(
            200, json={"bbs_artcl_seq": 1, "count": 2, "items": items}
        )

    redis = fake_redis()
    files = await get_attachments(make_client(handler), redis, "p", 1, 3600)

    assert [f["orginl_nm"] for f in files] == ["a.hwp"]
    assert len(calls) == 1
    key, value = redis.set.await_args.args[:2]
    assert key == "p:attachments:1" and json.loads(value) == files
    assert redis.set.await_args.kwargs["ex"] == 3600


async def test_cache_hit_does_not_call_school() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise AssertionError("school must not be called")

    cached = json.dumps([{"bbs_artcl_seq": 1, "orginl_nm": "a", "down_path": GOOD}])
    files = await get_attachments(make_client(handler), fake_redis(cached), "p", 1, 60)
    assert files[0]["orginl_nm"] == "a"


async def test_fatal_status_sets_block_flag_and_blocks_next_call() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(429, json={"error": {"code": "x", "message": "m"}})

    redis = fake_redis()
    with pytest.raises(SchoolApiError):
        await get_attachments(make_client(handler), redis, "p", 1, 60)
    assert redis.set.await_args.args[0] == "p:school_blocked"

    with pytest.raises(SchoolBlocked):
        await get_attachments(
            make_client(handler), fake_redis(blocked=True), "p", 2, 60
        )


async def test_school_call_rate_is_capped_per_minute() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise AssertionError("school must not be called over the cap")

    redis = fake_redis()
    redis.incr = AsyncMock(return_value=MAX_SCHOOL_CALLS_PER_MINUTE + 1)
    with pytest.raises(SchoolBlocked):
        await get_attachments(make_client(handler), redis, "p", 1, 60)


async def test_first_call_in_window_sets_expiry() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"bbs_artcl_seq": 1, "count": 0, "items": []})

    redis = fake_redis()
    await get_attachments(make_client(handler), redis, "p", 1, 60)
    redis.expire.assert_awaited_once()
