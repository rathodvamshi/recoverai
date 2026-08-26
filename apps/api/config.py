"""API configuration. Every knob is an env var prefixed RECOVERAI_ (or .env)."""
from __future__ import annotations
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="RECOVERAI_", env_file=".env", extra="ignore")

    database_url: str = "sqlite:///./recoverai.db"
    artifact_dir: Path = PROJECT_ROOT / "models" / "artifacts"
    results_dir: Path = PROJECT_ROOT / "recoverai" / "results"
    api_token: str | None = None          # when set, X-API-Token is required
    cors_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]
    provider: str = "simulator"
    razorpay_mode: str = "test"
    razorpay_key_id: str | None = None
    razorpay_key_secret: str | None = None
    razorpay_webhook_secret: str | None = None


@lru_cache
def get_settings() -> Settings:
    return Settings()
