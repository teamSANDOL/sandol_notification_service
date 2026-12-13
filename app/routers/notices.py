from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app import queries
from app.attachments import SchoolBlocked, get_attachments
from app.deps import get_session
from app.refresh import refresh_notices
from app.schema_helpers import to_item
from app.schemas import Attachment, NoticeDetail, NoticeList, Site
from app.school_api import SchoolApiError

router = APIRouter(tags=["notices"])
Session = Annotated[AsyncSession, Depends(get_session)]


@router.get("/notices", response_model=NoticeList)
async def list_notices(
    session: Session,
    q: Annotated[
        str | None, Query(max_length=100, description="제목, 본문 검색어")
    ] = None,
    site_id: Annotated[str | None, Query(max_length=32, description="학과")] = None,
    bbs_setup_seq: Annotated[int | None, Query(description="게시판 번호")] = None,
    date_from: Annotated[date | None, Query(description="등록일 시작")] = None,
    date_to: Annotated[date | None, Query(description="등록일 끝, 당일 포함")] = None,
    after: Annotated[int | None, Query(ge=0, description="이 번호보다 큰 글")] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> NoticeList:
    if date_from and date_to and date_from > date_to:
        raise HTTPException(422, detail="date_from must not be after date_to")
    filters = queries.notice_filters(
        q=q,
        site_id=site_id,
        bbs_setup_seq=bbs_setup_seq,
        date_from=date_from,
        date_to=date_to,
        after=after,
    )
    total, rows = await queries.search_notices(session, filters, limit, offset)
    return NoticeList(
        total=total, limit=limit, offset=offset, items=[to_item(r) for r in rows]
    )


@router.post("/notices/refresh")
async def refresh_notice_list(request: Request, session: Session) -> dict[str, str]:
    state = request.app.state
    if not state.settings.development_frontend_mode:
        raise HTTPException(404, detail="not found")
    if state.school is None:
        return {"status": "unavailable"}
    result = await refresh_notices(
        state.school, session, state.redis, state.settings.redis_key_prefix
    )
    return {"status": result}


@router.get("/sites", response_model=list[Site])
async def list_sites(session: Session) -> list[dict]:
    return await queries.list_sites(session)


@router.get("/notices/{seq}", response_model=NoticeDetail)
async def notice_detail(seq: int, session: Session) -> NoticeDetail:
    notice = await queries.get_notice(session, seq)
    if notice is None:
        raise HTTPException(404, detail="notice not found")
    return NoticeDetail.model_validate(
        {
            **to_item(notice).model_dump(),
            "content": notice.content,
            "body_blocks": notice.body_blocks,
        }
    )


@router.get("/notices/{seq}/attachments", response_model=list[Attachment])
async def notice_attachments(
    seq: int, request: Request, session: Session
) -> list[dict]:
    state = request.app.state
    if state.school is None:
        raise HTTPException(503, detail={"code": "school_key_missing"})
    # 우리 DB 에 있는 글만 학교에 묻는다.
    if await queries.get_notice(session, seq) is None:
        raise HTTPException(404, detail="notice not found")
    try:
        return await get_attachments(
            state.school,
            state.redis,
            state.settings.redis_key_prefix,
            seq,
            state.settings.attachments_cache_ttl_seconds,
        )
    except SchoolBlocked:
        raise HTTPException(503, detail={"code": "school_blocked"}) from None
    except SchoolApiError as exc:
        raise HTTPException(
            502, detail={"code": "school_error", "status": exc.status}
        ) from exc
