from functools import lru_cache

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "SceneChoice"
    app_env: str = "development"
    debug: bool = False
    # Persistence is introduced in M2. The default is a file next to the
    # process working directory; deployments should set
    # SCENECHOICE_DATABASE_URL to an absolute path (see docs/ARCHITECTURE.md).
    database_url: str = Field(default="sqlite:///./scenechoice.db", min_length=1)
    deepseek_api_key: SecretStr | None = None
    deepseek_base_url: str = "https://api.deepseek.com"
    deepseek_model: str = "deepseek-chat"
    deepseek_timeout_seconds: float = Field(default=30.0, gt=0, le=120)
    deepseek_max_tokens: int = Field(default=4096, ge=256, le=8192)
    story_planning_max_attempts: int = Field(default=3, ge=1, le=5)
    story_planning_retry_base_seconds: float = Field(default=0.5, ge=0, le=10)
    story_planning_retry_max_seconds: float = Field(default=8.0, ge=0, le=60)
    cors_origins: str = Field(
        default="http://localhost:5173,http://127.0.0.1:5173"
    )
    rate_limit_enabled: bool = True
    rate_limit_window_seconds: int = Field(default=60, ge=1, le=3600)
    rate_limit_story_create: int = Field(default=5, ge=1, le=1000)
    rate_limit_narration: int = Field(default=20, ge=1, le=1000)
    rate_limit_preset_start: int = Field(default=30, ge=1, le=1000)
    trust_proxy_headers: bool = False

    @field_validator("cors_origins")
    @classmethod
    def reject_cors_wildcard(cls, value: str) -> str:
        if any("*" in item.strip() for item in value.split(",")):
            raise ValueError("SCENECHOICE_CORS_ORIGINS does not support '*'")
        return value

    def cors_origin_list(self) -> list[str]:
        origins: list[str] = []
        seen: set[str] = set()
        for raw_origin in self.cors_origins.split(","):
            origin = raw_origin.strip().rstrip("/")
            if origin and origin not in seen:
                origins.append(origin)
                seen.add(origin)
        return origins

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_prefix="SCENECHOICE_",
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()
