from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    debug: bool = False
    database_url: str = (
        "postgresql+asyncpg://notification:notification@localhost:5432/notification"
    )
    redis_url: str = "redis://localhost:6379/0"
    redis_key_prefix: str = "notification"
    school_api_base_url: str = "https://school-api.example.invalid"
    school_api_key: str = ""
    notice_polling_enabled: bool = True
    notice_poll_interval_seconds: int = 300
    attachments_cache_ttl_seconds: int = 3600
    api_docs_enabled: bool = False
    development_frontend_mode: bool = False
    cors_allowed_origins: list[str] = Field(default_factory=list)
