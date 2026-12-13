import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress
from pathlib import Path

import httpx
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.config import Settings
from app.models import ensure_notice_schema, notice_json
from app.notices import poll_forever
from app.routers.notices import router as notices_router
from app.routers.web import router as web_router
from app.school_api import SchoolClient

PATH_PREFIX = "/notification"
WEB_DIR = Path(__file__).resolve().parent / "web"


def create_app(settings: Settings | None = None) -> FastAPI:
    config = settings or Settings()
    engine = create_async_engine(
        config.database_url, pool_pre_ping=True, json_serializer=notice_json
    )
    db = async_sessionmaker(engine, expire_on_commit=False)
    redis = Redis.from_url(config.redis_url)
    http = httpx.AsyncClient(base_url=config.school_api_base_url, timeout=10)
    # 키가 없으면(로컬, 테스트) 학교 API 를 호출하지 않는다.
    school = (
        SchoolClient(http, config.school_api_key) if config.school_api_key else None
    )

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        async with engine.begin() as conn:
            await ensure_notice_schema(conn)
        poller = None
        if school is not None and config.notice_polling_enabled:
            poller = asyncio.create_task(
                poll_forever(school, db, redis, config.notice_poll_interval_seconds)
            )
        try:
            yield
        finally:
            if poller:
                poller.cancel()
                with suppress(asyncio.CancelledError):
                    await poller
            await http.aclose()
            await redis.aclose()
            await engine.dispose()

    app = FastAPI(
        title="Sandol Notification Service",
        version="0.1.0",
        debug=config.debug,
        docs_url=f"{PATH_PREFIX}/docs" if config.api_docs_enabled else None,
        redoc_url=None,
        openapi_url=f"{PATH_PREFIX}/openapi.json" if config.api_docs_enabled else None,
        lifespan=lifespan,
    )
    app.state.settings = config
    app.state.db = db
    app.state.redis = redis
    app.state.school = school
    # 개발용 프론트엔드는 모드가 켜진 경우에만 등록한다. 꺼지면 경로가 없어 404다.
    if config.development_frontend_mode:
        app.mount(
            f"{PATH_PREFIX}/static",
            StaticFiles(directory=WEB_DIR / "static"),
            name="static",
        )
        app.include_router(web_router, prefix=PATH_PREFIX)
    app.include_router(notices_router, prefix=PATH_PREFIX)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=config.cors_allowed_origins,
        allow_credentials=False,
        allow_methods=["GET"],
        allow_headers=["Content-Type"],
    )

    @app.get(f"{PATH_PREFIX}/health", tags=["health"])
    async def health() -> dict[str, str]:
        """외부 연결 없이 프로세스 생존을 반환한다."""
        return {"status": "ok"}

    @app.get("/", include_in_schema=False)
    async def root() -> str:
        return "hello, world!"

    return app


app = create_app()
