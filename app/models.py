import json
from datetime import datetime
from functools import partial

from sqlalchemy import BigInteger, DateTime, Integer, String, Text, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.asyncio import AsyncConnection
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

# SQL_ASCII 개발 DB에는 JSON의 유니코드 이스케이프 대신 UTF-8을 보낸다.
notice_json = partial(json.dumps, ensure_ascii=False)


class Base(DeclarativeBase):
    pass


class Notice(Base):
    __tablename__ = "notices"

    bbs_artcl_seq: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    site_id: Mapped[str] = mapped_column(String(32))
    site_nm: Mapped[str | None] = mapped_column(String(100), nullable=True)
    bbs_setup_seq: Mapped[int] = mapped_column(Integer)
    bbs_nm: Mapped[str] = mapped_column(String(100))
    sj: Mapped[str] = mapped_column(String(500))
    writer: Mapped[str | None] = mapped_column(String(100), nullable=True)
    rgsde: Mapped[datetime] = mapped_column(DateTime, index=True)
    content: Mapped[str | None] = mapped_column(Text, nullable=True)
    body_blocks: Mapped[list | None] = mapped_column(JSONB(none_as_null=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


async def ensure_notice_schema(connection: AsyncConnection) -> None:
    await connection.run_sync(Base.metadata.create_all)
    await connection.execute(
        text("ALTER TABLE notices ADD COLUMN IF NOT EXISTS body_blocks JSONB")
    )
