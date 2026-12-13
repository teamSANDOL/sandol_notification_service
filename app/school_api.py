from datetime import datetime

import httpx
from pydantic import BaseModel, ConfigDict, field_validator

from app.notice_html import parse_notice_html

FATAL_STATUSES = {401, 403, 429}


class SchoolApiError(Exception):
    def __init__(self, status: int, message: str) -> None:
        super().__init__(f"school api {status}: {message}")
        self.status = status
        # 학교 가이드상 401, 403, 429 는 재시도하지 않는다.
        self.fatal = status in FATAL_STATUSES


class SchoolNotice(BaseModel):
    model_config = ConfigDict(extra="ignore")

    site_id: str
    site_nm: str | None = None
    bbs_setup_seq: int
    bbs_nm: str
    bbs_artcl_seq: int
    sj: str
    rgsde: datetime
    writer: str | None
    content: str | None = None
    body_blocks: list | None = None

    @field_validator("rgsde", mode="before")
    @classmethod
    def parse_rgsde(cls, value: object) -> object:
        if isinstance(value, str) and len(value) == 14:
            return datetime.strptime(value, "%Y%m%d%H%M%S")
        return value


class SchoolAttachment(BaseModel):
    model_config = ConfigDict(extra="ignore")

    bbs_artcl_seq: int
    orginl_nm: str
    down_path: str


class SchoolClient:
    def __init__(self, http: httpx.AsyncClient, api_key: str) -> None:
        self._http = http
        self._headers = {"X-API-Key": api_key}

    async def _get(self, path: str, params: dict[str, str] | None = None) -> dict:
        response = await self._http.get(path, params=params, headers=self._headers)
        if response.status_code != 200:
            try:
                message = response.json()["error"]["message"]
            except (ValueError, KeyError, TypeError):
                message = response.text[:200]
            raise SchoolApiError(response.status_code, message)
        return response.json()

    async def fetch_notices(self, date: str) -> list[SchoolNotice]:
        body = await self._get("/v1/notices", {"date": date})
        return [SchoolNotice.model_validate(i) for i in body["items"]]

    async def fetch_contents(self, date: str) -> list[SchoolNotice]:
        body = await self._get("/v1/notices/contents", {"date": date, "format": "html"})
        notices = [SchoolNotice.model_validate(i) for i in body["items"]]
        for notice in notices:
            notice.body_blocks = None
            if notice.content is not None:
                notice.content, notice.body_blocks = parse_notice_html(notice.content)
        return notices

    async def fetch_attachments(self, seq: int) -> list[SchoolAttachment]:
        body = await self._get(f"/v1/notices/{seq}/attachments")
        return [SchoolAttachment.model_validate(i) for i in body["items"]]
