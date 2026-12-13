"""PostgreSQL 과 Redis 가 있을 때만 도는 통합 테스트다.

TEST_DATABASE_URL 과 TEST_REDIS_URL 이 있어야 하고, 대상 DB 의 notices 테이블을 비운다.
"""

import asyncio
import os
import uuid

import httpx
import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.config import Settings
from app.main import create_app
from app.models import Base, ensure_notice_schema
from app.notices import save_new
from app.school_api import SchoolClient, SchoolNotice

DB_URL = os.environ.get("TEST_DATABASE_URL")
REDIS_URL = os.environ.get("TEST_REDIS_URL")

pytestmark = pytest.mark.skipif(
    not (DB_URL and REDIS_URL), reason="TEST_DATABASE_URL, TEST_REDIS_URL 필요"
)

GOOD = "https://www.tukorea.ac.kr/bbs/tukorea/107/678/download.do"
REFRESH_ROUTE = "/notification/notices/refresh"


def notice(seq, site, board_seq, board, sj, rgsde, content=None, writer="팀"):
    return SchoolNotice(
        site_id=site,
        site_nm={"ce": "컴퓨터공학부", "ceb": "생명화학공학과"}.get(site, site),
        bbs_setup_seq=board_seq,
        bbs_nm=board,
        bbs_artcl_seq=seq,
        sj=sj,
        rgsde=rgsde,
        writer=writer,
        content=content,
    )


SEED = [
    notice(1, "ce", 201, "공지사항", "겨울학기 안내", "20261201100000", "앱개발 수강"),
    notice(2, "ce", 201, "공지사항", "장학금 100% 지원", "20261203090000", "비교과"),
    notice(3, "ceb", 228, "공지사항", "실험실 안전교육", "20261203180000", "장학 언급"),
    notice(4, "tukorea", 107, "학사공지", "수강정정", "20261205120000", None, None),
]


@pytest.fixture
async def api():
    engine = create_async_engine(DB_URL)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        await conn.execute(text("TRUNCATE notices"))
    db = async_sessionmaker(engine, expire_on_commit=False)
    async with db() as session:
        assert await save_new(session, SEED) == [1, 2, 3, 4]

    calls = []
    refresh = {"status": 200}
    recent = [
        notice(
            1,
            "ce",
            201,
            "공지사항",
            "겨울학기 일정 수정",
            "20261201100000",
            '<p>새 본문</p><img src="/CrossEditor/poster.png" alt="">',
        ),
        notice(2, "ce", 201, "공지사항", "장학금 100% 지원", "20261203090000"),
        notice(
            5, "ce", 201, "공지사항", "새 학과 공지", "20261206090000", "학과 공지 본문"
        ),
    ]

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(str(request.url))
        if request.url.path == "/v1/notices/contents":
            if refresh["status"] != 200:
                return httpx.Response(
                    refresh["status"], json={"error": {"message": "test"}}
                )
            return httpx.Response(
                200, json={"items": [row.model_dump(mode="json") for row in recent]}
            )
        files = [{"bbs_artcl_seq": 1, "orginl_nm": "a.hwp", "down_path": GOOD}]
        return httpx.Response(
            200, json={"bbs_artcl_seq": 1, "count": 1, "items": files}
        )

    prefix = f"test-{uuid.uuid4().hex[:8]}"
    app = create_app(
        Settings(
            _env_file=None,
            database_url=DB_URL,
            redis_url=REDIS_URL,
            redis_key_prefix=prefix,
            school_api_key="test-key",
            development_frontend_mode=True,
        )
    )
    app.state.school = SchoolClient(
        httpx.AsyncClient(
            base_url="http://school.test", transport=httpx.MockTransport(handler)
        ),
        "test-key",
    )
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        client.calls = calls
        client.refresh = refresh
        client.redis = app.state.redis
        client.prefix = prefix
        yield client
    async for key in app.state.redis.scan_iter(f"{prefix}:*"):
        await app.state.redis.delete(key)
    await app.state.redis.aclose()
    await engine.dispose()
    await app.state.db.kw["bind"].dispose()


def seqs(response) -> list[int]:
    return [i["bbs_artcl_seq"] for i in response.json()["items"]]


async def test_list_is_newest_first_with_total(api) -> None:
    body = (await api.get("/notification/notices")).json()
    assert body["total"] == 4
    assert [i["bbs_artcl_seq"] for i in body["items"]] == [4, 3, 2, 1]


async def test_department_and_board_filters(api) -> None:
    assert seqs(await api.get("/notification/notices?site_id=ce")) == [2, 1]
    assert seqs(await api.get("/notification/notices?site_id=ceb")) == [3]
    assert seqs(await api.get("/notification/notices?bbs_setup_seq=107")) == [4]


async def test_keyword_matches_title_and_content(api) -> None:
    assert seqs(await api.get("/notification/notices?q=장학")) == [3, 2]
    assert seqs(await api.get("/notification/notices?q=앱개발")) == [1]
    assert seqs(await api.get("/notification/notices?q=%25")) == [2]


async def test_period_filter_includes_end_day(api) -> None:
    url = "/notification/notices?date_from=2026-12-03&date_to=2026-12-03"
    assert seqs(await api.get(url)) == [3, 2]


async def test_pagination(api) -> None:
    page = (await api.get("/notification/notices?limit=2&offset=2")).json()
    assert page["total"] == 4
    assert [i["bbs_artcl_seq"] for i in page["items"]] == [2, 1]


async def test_detail_has_content_and_404(api) -> None:
    assert (await api.get("/notification/notices/1")).json()["content"] == "앱개발 수강"
    assert (await api.get("/notification/notices/999")).status_code == 404


async def test_sites_lists_boards_with_counts(api) -> None:
    sites = {s["site_id"]: s for s in (await api.get("/notification/sites")).json()}
    assert sites["ce"]["count"] == 2
    assert sites["ce"]["boards"] == [
        {"bbs_setup_seq": 201, "bbs_nm": "공지사항", "count": 2}
    ]


async def test_attachments_are_fetched_once_then_cached(api) -> None:
    first = await api.get("/notification/notices/1/attachments")
    second = await api.get("/notification/notices/1/attachments")
    assert (
        first.json()
        == second.json()
        == [{"bbs_artcl_seq": 1, "orginl_nm": "a.hwp", "down_path": GOOD}]
    )
    assert len(api.calls) == 1
    assert (await api.get("/notification/notices/999/attachments")).status_code == 404
    assert len(api.calls) == 1


async def test_manual_refresh_shares_three_minute_cache(api) -> None:
    assert (await api.get("/notification/notices?site_id=ce")).json()["total"] == 2
    assert api.calls == []
    responses = await asyncio.gather(*(api.post(REFRESH_ROUTE) for _ in range(4)))
    assert sorted(response.json()["status"] for response in responses) == [
        "cached",
        "cached",
        "cached",
        "refreshed",
    ]
    assert len(api.calls) == 1
    url = httpx.URL(api.calls[0])
    assert url.path == "/v1/notices/contents"
    assert url.params["format"] == "html"
    key = f"{api.prefix}:notices_refresh"
    assert 175 <= await api.redis.ttl(key) <= 180
    assert seqs(await api.get("/notification/notices?site_id=ce")) == [5, 2, 1]
    meta = (await api.get("/notification/sites")).json()
    assert next(site for site in meta if site["site_id"] == "ce")["count"] == 3
    updated = (await api.get("/notification/notices/1")).json()
    assert updated["sj"] == "겨울학기 일정 수정"
    assert updated["content"] == "새 본문"
    assert (
        updated["body_blocks"][1]["src"]
        == "https://www.tukorea.ac.kr/CrossEditor/poster.png"
    )
    assert (await api.get("/notification/notices/2")).json()["content"] == "비교과"
    assert (await api.get("/notification/notices/4")).status_code == 200

    await api.redis.delete(key)
    assert (await api.post(REFRESH_ROUTE)).json() == {"status": "refreshed"}
    assert len(api.calls) == 2


@pytest.mark.parametrize("status", [401, 403, 429])
async def test_manual_refresh_stays_blocked_after_fatal_response(api, status) -> None:
    api.refresh["status"] = status
    assert (await api.post(REFRESH_ROUTE)).json() == {"status": "blocked"}
    await api.redis.delete(f"{api.prefix}:notices_refresh")
    await api.redis.delete(f"{api.prefix}:school_blocked")
    assert (await api.post(REFRESH_ROUTE)).json() == {"status": "blocked"}
    assert len(api.calls) == 1
    assert (await api.get("/notification/notices")).json()["total"] == 4


async def test_manual_refresh_reuses_existing_data_on_school_error(api) -> None:
    api.refresh["status"] = 502
    for _ in range(2):
        assert (await api.post(REFRESH_ROUTE)).json() == {"status": "unavailable"}
    assert len(api.calls) == 1
    assert (await api.get("/notification/notices")).json()["total"] == 4


async def test_save_new_fills_missing_content_without_republishing(api) -> None:
    engine = create_async_engine(DB_URL)
    db = async_sessionmaker(engine, expire_on_commit=False)
    async with db() as session:
        filled = [
            notice(
                4,
                "tukorea",
                107,
                "학사공지",
                "수강정정",
                "20261205120000",
                "채움",
                None,
            )
        ]
        assert await save_new(session, filled) == []
    detail = (await api.get("/notification/notices/4")).json()
    assert detail["content"] == "채움"
    await engine.dispose()


async def test_upgrade_keeps_legacy_notice_text():
    engine = create_async_engine(DB_URL)
    try:
        async with engine.begin() as conn:
            await conn.execute(
                text("CREATE TEMP TABLE notices (content TEXT) ON COMMIT DROP")
            )
            await conn.execute(text("INSERT INTO notices VALUES ('기존 본문')"))
            await ensure_notice_schema(conn)
            await ensure_notice_schema(conn)
            saved = (
                await conn.execute(text("SELECT content, body_blocks FROM notices"))
            ).one()
            assert saved == ("기존 본문", None)
    finally:
        await engine.dispose()
