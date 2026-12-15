from pathlib import Path

from pydantic import Field, ValidationError
from pydantic_settings import BaseSettings, SettingsConfigDict

from .errors import ConfigError


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        extra="ignore",
    )

    data_path: Path = Path("data/large.jsonl")
    log_level: str = "INFO"
    batch_size: int = Field(default=500, gt=0)
    api_token: str = ""
    api_base_url: str = ""


def load_settings() -> Settings:
    """Завантажує та перевіряє конфігурацію."""
    try:
        return Settings()
    except ValidationError as exc:
        raise ConfigError("invalid application configuration") from exc


def mask(secret: str) -> str:
    """Лишає видимими лише останні чотири символи."""
    if len(secret) <= 4:
        return "****"

    return "*" * (len(secret) - 4) + secret[-4:]
