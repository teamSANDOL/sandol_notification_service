import pytest
from httpx import ASGITransport, AsyncClient

from app.config import Settings
from app.main import create_app


def settings(**overrides) -> Settings:
    base = {
        "_env_file": None,
        "database_url": "postgresql+asyncpg://u:p@unreachable.invalid:5432/db",
        "redis_url": "redis://unreachable.invalid:6379/0",
        "school_api_key": "",
    }
    return Settings(**(base | overrides))


def client_for(**overrides) -> AsyncClient:
    return AsyncClient(
        transport=ASGITransport(app=create_app(settings(**overrides))),
        base_url="http://test",
    )


async def test_health_needs_no_external_connection() -> None:
    async with client_for() as client:
        response = await client.get("/notification/health")
    assert response.json() == {"status": "ok"}


@pytest.mark.parametrize(
    "query",
    [
        "date_from=2026-12-05&date_to=2026-12-01",
        "date_from=not-a-date",
        "limit=0",
        "limit=201",
        "offset=-1",
        "bbs_setup_seq=abc",
        "q=" + "a" * 101,
    ],
)
async def test_invalid_list_queries_are_rejected_before_db(query: str) -> None:
    async with client_for() as client:
        response = await client.get(f"/notification/notices?{query}")
    assert response.status_code == 422


async def test_attachments_without_school_key_is_503_before_db() -> None:
    # 키가 없으면 DB 를 보기 전에 막는다. 학교 호출 자체가 불가능하다.
    async with client_for() as client:
        response = await client.get("/notification/notices/1/attachments")
    assert response.status_code == 503


async def test_manual_refresh_requires_the_development_screen() -> None:
    async with client_for(development_frontend_mode=False) as client:
        response = await client.post("/notification/notices/refresh")
    assert response.status_code == 404

    async with client_for(development_frontend_mode=True) as client:
        response = await client.post("/notification/notices/refresh")
    assert response.json() == {"status": "unavailable"}


def test_polling_is_on_by_default_and_can_be_disabled() -> None:
    assert settings().notice_polling_enabled is True
    assert settings(notice_polling_enabled=False).notice_polling_enabled is False
