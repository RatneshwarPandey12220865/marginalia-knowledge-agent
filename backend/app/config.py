from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="MARGINALIA_", extra="ignore")

    environment: Literal["development", "test", "production"] = "development"
    database_url: str = "sqlite:///./marginalia.db"
    jwt_secret: str = "development-only-secret-change-me-now"
    session_hours: int = 12
    max_upload_mb: int = 20

    # "local" runs two small open models on the CPU. "hashing" needs no download, finds less, and
    # is meant for tests.
    retrieval_models: Literal["local", "hashing"] = "local"
    model_cache: Path = Path("models")

    llm_provider: Literal["auto", "claude", "offline"] = "auto"
    claude_model: str = "claude-opus-5-6"
    claude_effort: Literal["low", "medium", "high"] = "medium"
    max_turns: int = 10

    def check_production(self) -> None:
        if self.environment == "production" and self.jwt_secret.startswith("development-only"):
            raise RuntimeError("Set MARGINALIA_JWT_SECRET in production")


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    settings.check_production()
    return settings
