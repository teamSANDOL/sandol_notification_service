from datetime import datetime

from pydantic import BaseModel, ConfigDict


class NoticeItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    bbs_artcl_seq: int
    site_id: str
    site_nm: str | None
    bbs_setup_seq: int
    bbs_nm: str
    sj: str
    writer: str | None
    rgsde: datetime
    snippet: str = ""


class NoticeDetail(NoticeItem):
    content: str | None
    body_blocks: list | None = None


class NoticeList(BaseModel):
    total: int
    limit: int
    offset: int
    items: list[NoticeItem]


class Board(BaseModel):
    bbs_setup_seq: int
    bbs_nm: str
    count: int


class Site(BaseModel):
    site_id: str
    site_nm: str
    count: int
    boards: list[Board]


class Attachment(BaseModel):
    bbs_artcl_seq: int
    orginl_nm: str
    down_path: str
