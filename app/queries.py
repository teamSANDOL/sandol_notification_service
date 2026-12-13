from datetime import date, datetime, time, timedelta

from sqlalchemy import ColumnElement, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import defer

from app.models import Notice


def escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def snippet(content: str | None, length: int = 120) -> str:
    text = " ".join((content or "").split())
    return text[:length] + "..." if len(text) > length else text


def notice_filters(
    *,
    q: str | None = None,
    site_id: str | None = None,
    bbs_setup_seq: int | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    after: int | None = None,
) -> list[ColumnElement[bool]]:
    filters: list[ColumnElement[bool]] = []
    if q:
        pattern = f"%{escape_like(q)}%"
        filters.append(
            or_(
                Notice.sj.ilike(pattern, escape="\\"),
                Notice.content.ilike(pattern, escape="\\"),
            )
        )
    if site_id:
        filters.append(Notice.site_id == site_id)
    if bbs_setup_seq is not None:
        filters.append(Notice.bbs_setup_seq == bbs_setup_seq)
    if date_from:
        filters.append(Notice.rgsde >= datetime.combine(date_from, time.min))
    if date_to:
        # 종료일 당일을 포함하려고 다음 날 0시 미만으로 자른다.
        filters.append(
            Notice.rgsde < datetime.combine(date_to + timedelta(days=1), time.min)
        )
    if after is not None:
        filters.append(Notice.bbs_artcl_seq > after)
    return filters


async def search_notices(
    session: AsyncSession,
    filters: list[ColumnElement[bool]],
    limit: int,
    offset: int,
) -> tuple[int, list[Notice]]:
    total = (
        await session.execute(select(func.count()).select_from(Notice).where(*filters))
    ).scalar_one()
    rows = (
        (
            await session.execute(
                select(Notice).options(defer(Notice.body_blocks))
                .where(*filters)
                .order_by(Notice.rgsde.desc(), Notice.bbs_artcl_seq.desc())
                .limit(limit)
                .offset(offset)
            )
        )
        .scalars()
        .all()
    )
    return total, list(rows)


async def get_notice(session: AsyncSession, seq: int) -> Notice | None:
    return await session.get(Notice, seq)


async def list_sites(session: AsyncSession) -> list[dict]:
    stmt = (
        select(
            Notice.site_id,
            Notice.site_nm,
            Notice.bbs_setup_seq,
            Notice.bbs_nm,
            func.count().label("count"),
        )
        .group_by(Notice.site_id, Notice.site_nm, Notice.bbs_setup_seq, Notice.bbs_nm)
        .order_by(Notice.site_id, Notice.bbs_setup_seq)
    )
    sites: dict[str, dict] = {}
    for site_id, site_nm, seq, bbs_nm, count in (await session.execute(stmt)).all():
        site = sites.setdefault(
            site_id,
            {
                "site_id": site_id,
                "site_nm": (site_nm or "").strip(),
                "count": 0,
                "boards": [],
            },
        )
        site["count"] += count
        site["boards"].append({"bbs_setup_seq": seq, "bbs_nm": bbs_nm, "count": count})
    return sorted(sites.values(), key=lambda s: -s["count"])
