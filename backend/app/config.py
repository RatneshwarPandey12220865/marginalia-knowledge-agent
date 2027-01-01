import os
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=("../.env", ".env"),  # the same file Docker Compose reads, or one in backend/
        env_prefix="MARGINALIA_",
        env_ignore_empty=True,
        extra="ignore",
    )

    environment: Literal["development", "test", "production"] = "development"
    database_url: str = "sqlite:///./marginalia.db"
    jwt_secret: str = "development-only-secret-change-me-now"
    session_hours: int = 12
    max_upload_mb: int = 20

    # "local" runs two small open models on the CPU. "hashing" needs no download, finds less, and
    # is meant for tests.
    retrieval_models: Literal["local", "hashing"] = "local"
    model_cache: Path = Path("models")

    # "auto" takes DeepSeek when its key is set, then Claude when it has a credential, and
    # the built-in rules otherwise.
    llm_provider: Literal["auto", "deepseek", "claude", "offline"] = "auto"
    deepseek_api_key: SecretStr = Field(SecretStr(""), validation_alias="DEEPSEEK_API_KEY")
    deepseek_model: str = "deepseek-flash"
    deepseek_effort: Literal["none", "low", "high", "max"] = "high"
    claude_model: str = "claude-opus-5-6"
    claude_effort: Literal["low", "medium", "high"] = "medium"
    max_turns: int = 10

    @property
    def provider(self) -> str:
        if self.llm_provider != "auto":
            return self.llm_provider
        if self.deepseek_api_key:
            return "deepseek"
        if os.getenv("ANTHROPIC_API_KEY") or os.getenv("ANTHROPIC_AUTH_TOKEN"):
            return "claude"
        return "offline"

    def check_production(self) -> None:
        if self.environment == "production" and self.jwt_secret.startswith("development-only"):
            raise RuntimeError("Set MARGINALIA_JWT_SECRET in production")


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    settings.check_production()
    return settings
