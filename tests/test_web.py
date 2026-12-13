from html.parser import HTMLParser
from urllib.parse import urljoin

from httpx import ASGITransport, AsyncClient

from app.config import Settings
from app.main import create_app


class AssetParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.assets: list[str] = []

    def handle_starttag(self, tag, attrs) -> None:
        values = dict(attrs)
        if tag == "link" and values.get("rel") == "stylesheet":
            path = values.get("href")
        elif tag == "script":
            path = values.get("src")
        else:
            return
        if path is not None:
            self.assets.append(path)


def client(**overrides) -> AsyncClient:
    config = Settings(
        _env_file=None,
        database_url="postgresql+asyncpg://u:p@unreachable.invalid:5432/db",
        redis_url="redis://unreachable.invalid:6379/0",
        school_api_key="",
        **overrides,
    )
    return AsyncClient(
        transport=ASGITransport(app=create_app(config)), base_url="http://test"
    )


async def test_page_serves_linked_assets() -> None:
    async with client(development_frontend_mode=True) as c:
        response = await c.get("/notification/")
        assert response.status_code == 200
        assert response.headers["cache-control"] == "no-store"
        assert "공지사항 확인" in response.text
        parser = AssetParser()
        parser.feed(response.text)
        assert len(parser.assets) == 2
        for path in parser.assets:
            asset = await c.get(urljoin("/notification/", path))
            assert asset.status_code == 200 and asset.content
        assert (await c.get("/notification/static/missing.js")).status_code == 404


async def test_frontend_hidden_when_mode_off() -> None:
    async with client(development_frontend_mode=False) as c:
        assert (await c.get("/notification/")).status_code == 404
        assert (await c.get("/notification/static/js/app.js")).status_code == 404
        assert (await c.get("/notification/health")).json() == {"status": "ok"}


async def test_docs_follow_flag() -> None:
    async with client(api_docs_enabled=False) as c:
        assert (await c.get("/notification/docs")).status_code == 404
    async with client(api_docs_enabled=True) as c:
        assert (await c.get("/notification/openapi.json")).status_code == 200
