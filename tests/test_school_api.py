import json
from pathlib import Path

import httpx
import pytest

from app.school_api import SchoolApiError, SchoolClient

FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "notices.json").read_text())


def make_client(handler) -> SchoolClient:
    http = httpx.AsyncClient(
        base_url="http://school.test", transport=httpx.MockTransport(handler)
    )
    return SchoolClient(http, api_key="test-key")


async def test_fetch_notices_parses_items_and_ignores_unknown_fields() -> None:
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["key"] = request.headers["X-API-Key"]
        seen["url"] = str(request.url)
        return httpx.Response(200, json=FIXTURE)

    notices = await make_client(handler).fetch_notices("20261104")

    assert seen["key"] == "test-key"
    assert seen["url"].endswith("/v1/notices?date=20261104")
    assert [n.bbs_artcl_seq for n in notices] == [12346, 12345]
    assert notices[0].sj == "수강정정 안내"
    assert notices[0].rgsde.year == 2026 and notices[0].rgsde.hour == 10


@pytest.mark.parametrize("status", [401, 403, 429])
async def test_fatal_statuses_are_flagged_as_no_retry(status: int) -> None:
    body = {"error": {"code": "x", "message": "m"}}

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(status, json=body)

    with pytest.raises(SchoolApiError) as exc:
        await make_client(handler).fetch_notices("20261104")
    assert exc.value.status == status
    assert exc.value.fatal is True


async def test_server_error_is_not_fatal() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, json={"error": {"code": "x", "message": "m"}})

    with pytest.raises(SchoolApiError) as exc:
        await make_client(handler).fetch_notices("20261104")
    assert exc.value.fatal is False


async def test_null_writer_is_accepted() -> None:
    item = {**FIXTURE["items"][0], "writer": None, "site_nm": " 자율전공 "}

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"from_date": "x", "count": 1, "items": [item]})

    notices = await make_client(handler).fetch_notices("20261104")
    assert notices[0].writer is None


CONTENTS = json.loads(
    (Path(__file__).parent / "fixtures" / "contents.json").read_text()
)
ATTACHMENTS = json.loads(
    (Path(__file__).parent / "fixtures" / "attachments.json").read_text()
)


async def test_fetch_contents_requests_html_format_and_keeps_plain_fallback() -> None:
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        return httpx.Response(200, json=CONTENTS)

    notices = await make_client(handler).fetch_contents("20261204")

    assert seen["url"].endswith("/v1/notices/contents?date=20261204&format=html")
    assert notices[0].content.startswith("겨울학기 수강 안내")
    assert notices[0].site_id == "ce"


async def test_fetch_attachments_parses_items() -> None:
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        return httpx.Response(200, json=ATTACHMENTS)

    files = await make_client(handler).fetch_attachments(155400)

    assert seen["url"].endswith("/v1/notices/155400/attachments")
    assert files[0].orginl_nm == "안내문.hwp"
    assert files[0].down_path.startswith("https://www.tukorea.ac.kr/")


async def test_fetch_attachments_fatal_status() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(429, json={"error": {"code": "x", "message": "m"}})

    with pytest.raises(SchoolApiError) as exc:
        await make_client(handler).fetch_attachments(1)
    assert exc.value.fatal is True
