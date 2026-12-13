import asyncio
import logging
from datetime import datetime, timedelta, timezone

from redis.asyncio import Redis
from sqlalchemy import bindparam, func, or_, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.models import Notice
from app.school_api import SchoolApiError, SchoolClient, SchoolNotice

log = logging.getLogger(__name__)

NEW_NOTICE_CHANNEL = "notice.new"
KST = timezone(timedelta(hours=9))
INSERT_CHUNK = 500


def today_kst() -> str:
    return datetime.now(KST).strftime("%Y%m%d")


async def save_new(
    session: AsyncSession, items: list[SchoolNotice], *, refresh_existing: bool = False
) -> list[int]:
    """DB 에 없던 글만 넣고 새로 들어간 bbs_artcl_seq 를 돌려준다.

    백필은 비어 있는 본문만 채우고, 수동 조회는 기존 글도 학교 응답에 맞춰 갱신한다.
    """
    if not items:
        return []
    rows = [i.model_dump() for i in items]
    inserted: list[int] = []
    for start in range(0, len(rows), INSERT_CHUNK):
        stmt = (
            insert(Notice)
            .values(rows[start : start + INSERT_CHUNK])
            .on_conflict_do_nothing(index_elements=["bbs_artcl_seq"])
            .returning(Notice.bbs_artcl_seq)
        )
        inserted += (await session.execute(stmt)).scalars().all()
    known = set(inserted)
    existing = [row for row in rows if row["bbs_artcl_seq"] not in known]
    if existing and refresh_existing:
        fields = existing[0].keys() - {"bbs_artcl_seq", "content", "body_blocks"}
        table = Notice.__table__
        await session.execute(
            update(table)
            .where(table.c.bbs_artcl_seq == bindparam("b_seq"))
            .values(
                {field: bindparam(field) for field in fields}
                | {
                    "content": func.coalesce(bindparam("content"), table.c.content),
                    "body_blocks": func.coalesce(
                        bindparam("body_blocks", type_=table.c.body_blocks.type),
                        table.c.body_blocks,
                    ),
                }
            ),
            [
                {name: value for name, value in row.items() if name != "bbs_artcl_seq"}
                | {"b_seq": row["bbs_artcl_seq"]}
                for row in existing
            ],
        )
    elif fills := [
        {
            "b_seq": row["bbs_artcl_seq"],
            "b_content": row["content"],
            "b_blocks": row["body_blocks"],
        }
        for row in existing
        if row["content"] is not None or row["body_blocks"] is not None
    ]:
        table = Notice.__table__
        # ORM update 는 목록 인자를 PK 일괄 갱신으로 해석해서 Core 로 실행한다.
        await session.execute(
            update(table)
            .where(
                table.c.bbs_artcl_seq == bindparam("b_seq"),
                table.c.body_blocks.is_(None),
                or_(
                    table.c.content.is_(None),
                    bindparam("b_blocks", type_=table.c.body_blocks.type).is_not(None),
                ),
            )
            .values(
                content=func.coalesce(bindparam("b_content"), table.c.content),
                body_blocks=bindparam("b_blocks"),
            ),
            fills,
        )
    await session.commit()
    return inserted


async def poll_once(
    client: SchoolClient,
    db: async_sessionmaker[AsyncSession],
    redis: Redis,
    date: str,
) -> list[SchoolNotice]:
    items = await client.fetch_contents(date)
    async with db() as session:
        new_ids = set(await save_new(session, items))
    new = [i for i in items if i.bbs_artcl_seq in new_ids]
    # 오래된 글부터 알린다. 본문은 크니 발행하지 않고 조회 API 로 가져가게 한다.
    for notice in sorted(new, key=lambda n: n.bbs_artcl_seq):
        await redis.publish(
            NEW_NOTICE_CHANNEL,
            notice.model_dump_json(exclude={"content", "body_blocks"}),
        )
    return new


async def poll_forever(
    client: SchoolClient,
    db: async_sessionmaker[AsyncSession],
    redis: Redis,
    interval_seconds: int,
) -> None:
    while True:
        try:
            new = await poll_once(client, db, redis, today_kst())
            log.info("notice poll ok, new=%d", len(new))
        except SchoolApiError as exc:
            log.error("notice poll failed: %s", exc)
            if exc.fatal:
                # 401, 403, 429 뒤에는 학교 가이드에 따라 다시 호출하지 않는다.
                log.error("fatal school api status, polling stopped")
                return
        except Exception:
            log.exception("notice poll error")
        await asyncio.sleep(interval_seconds)
