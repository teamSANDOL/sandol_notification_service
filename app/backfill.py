"""최근 N일 공지를 본문까지 학교 API 에서 한 번만 받아 채운다.

사용: python -m app.backfill --days 14
호출은 /v1/notices/contents 한 번이다. 실패해도 다시 호출하지 않는다.
"""

import argparse
import asyncio
from datetime import datetime, timedelta

import httpx
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.config import Settings
from app.models import ensure_notice_schema, notice_json
from app.notices import KST, save_new
from app.school_api import SchoolClient

MAX_DAYS = 29  # 학교 API 는 오늘 기준 30일 전까지만 허용한다.


def start_date(days: int, now: datetime | None = None) -> str:
    if not 0 <= days <= MAX_DAYS:
        raise ValueError(f"days must be between 0 and {MAX_DAYS}")
    base = now or datetime.now(KST)
    return (base - timedelta(days=days)).strftime("%Y%m%d")


async def backfill(settings: Settings, days: int) -> tuple[int, int]:
    if not settings.school_api_key:
        raise SystemExit("SCHOOL_API_KEY is not set")
    date = start_date(days)
    async with httpx.AsyncClient(
        base_url=settings.school_api_base_url, timeout=60
    ) as http:
        items = await SchoolClient(http, settings.school_api_key).fetch_contents(date)
    engine = create_async_engine(settings.database_url, json_serializer=notice_json)
    try:
        async with engine.begin() as conn:
            await ensure_notice_schema(conn)
        async with async_sessionmaker(engine, expire_on_commit=False)() as session:
            inserted = await save_new(session, items)
    finally:
        await engine.dispose()
    return len(items), len(inserted)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--days", type=int, default=14)
    args = parser.parse_args()
    fetched, inserted = asyncio.run(backfill(Settings(), args.days))
    print(f"fetched={fetched} inserted={inserted}")


if __name__ == "__main__":
    main()
