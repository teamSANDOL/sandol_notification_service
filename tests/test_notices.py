import json
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import httpx

from app import notices
from app.school_api import SchoolClient

FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "notices.json").read_text())


def make_client(status: int = 200) -> SchoolClient:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(status, json=FIXTURE if status == 200 else {})

    http = httpx.AsyncClient(
        base_url="http://school.test", transport=httpx.MockTransport(handler)
    )
    return SchoolClient(http, api_key="k")


def fake_db() -> MagicMock:
    session = MagicMock()
    session.__aenter__ = AsyncMock(return_value=session)
    session.__aexit__ = AsyncMock(return_value=None)
    return MagicMock(return_value=session)


async def test_poll_once_publishes_only_new_notices_oldest_first(monkeypatch) -> None:
    monkeypatch.setattr(notices, "save_new", AsyncMock(return_value=[12346, 12345]))
    redis = MagicMock(publish=AsyncMock())

    new = await notices.poll_once(make_client(), fake_db(), redis, "20261104")

    assert [n.bbs_artcl_seq for n in new] == [12346, 12345]
    published = [json.loads(c.args[1]) for c in redis.publish.await_args_list]
    assert [p["bbs_artcl_seq"] for p in published] == [12345, 12346]
    assert redis.publish.await_args_list[0].args[0] == notices.NEW_NOTICE_CHANNEL


async def test_poll_once_publishes_nothing_when_all_known(monkeypatch) -> None:
    monkeypatch.setattr(notices, "save_new", AsyncMock(return_value=[]))
    redis = MagicMock(publish=AsyncMock())

    new = await notices.poll_once(make_client(), fake_db(), redis, "20261104")

    assert new == []
    redis.publish.assert_not_awaited()


async def test_poll_forever_stops_after_fatal_status(monkeypatch) -> None:
    sleep = AsyncMock()
    monkeypatch.setattr(notices.asyncio, "sleep", sleep)

    await notices.poll_forever(make_client(403), fake_db(), MagicMock(), 300)

    sleep.assert_not_awaited()
