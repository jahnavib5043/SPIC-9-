import os
import secrets
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


def _ephemeral_secret() -> str:
    """Generate a per-process ephemeral key when SECRET_KEY is not set in env/.env."""
    return secrets.token_urlsafe(48)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=os.path.join(os.path.dirname(os.path.dirname(__file__)), ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    DATABASE_URL: str = "mysql+pymysql://root:@localhost:3306/paypilot"
    SQLITE_FALLBACK_PATH: str = os.path.join(
        os.path.dirname(os.path.abspath(__file__)), "paypilot.db"
    )
    SECRET_KEY: str = ""
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 43200
    ALLOWED_ORIGINS: str = "http://localhost:8000,http://127.0.0.1:8000,http://10.0.2.2:8000"

    ANTHROPIC_API_KEY: str | None = None
    PAYPILOT_AI_MODEL: str = "claude-3-5-haiku-latest"
    AI_TIMEOUT_SECONDS: int = 12
    AI_FALLBACK_ENABLED: bool = True

    REDIS_URL: str | None = None
    FCM_SERVER_KEY: str | None = None

    def model_post_init(self, __context, /) -> None:
        if not self.SECRET_KEY:
            self.SECRET_KEY = _ephemeral_secret()


@lru_cache
def get_settings() -> Settings:
    return Settings()
