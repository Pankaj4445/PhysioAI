from functools import lru_cache
from typing import Literal

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    environment: Literal["development", "production"] = "development"
    database_url: str = "postgresql+asyncpg://physio:physio@localhost:5432/physio"
    redis_url: str = "redis://localhost:6379/0"
    db_pool_size: int = 10
    db_max_overflow: int = 10
    jwt_secret: str = Field(default="dev-only-secret-change-before-deploying", min_length=32)
    cors_origins: list[str] = ["http://localhost:3000", "http://localhost:5173"]
    cookie_secure: bool = True
    doctor_registration_code: str = ""
    ai_provider: Literal["mock", "openai", "gemini", "anthropic", "ollama"] = "mock"
    ai_api_key: str = ""
    ai_model: str = ""
    ollama_url: str = "http://localhost:11434"
    ollama_num_thread: int = Field(default=4, ge=1, le=64)
    ollama_timeout_seconds: int = Field(default=120, ge=30, le=150)
    embedding_provider: Literal["mock", "openai"] = "mock"
    embedding_api_key: str = ""
    replicate_api_key: str = ""
    replicate_model_version: str = ""
    media_dir: str = "/media"
    smtp_host: str = ""
    smtp_port: int = 465
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_from: str = ""

    @model_validator(mode="after")
    def validate_production(self):
        if self.environment == "production" and (
            self.jwt_secret.startswith("dev-only") or not self.cookie_secure
        ):
            raise ValueError("Production requires a unique JWT secret and secure cookies")
        if self.smtp_host and not self.smtp_from:
            raise ValueError("SMTP_FROM is required when SMTP_HOST is configured")
        return self


@lru_cache
def settings() -> Settings:
    return Settings()
