
"""Typed configuration + secrets, loaded from environment variables."""

from __future__ import annotations

from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

_PROJECT_ROOT = Path(__file__).resolve().parent.parent


class Config(BaseSettings):
    """Runtime settings and optional secrets."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Output
    runs_dir: Path = _PROJECT_ROOT / "runs"
    queue_path: Path = _PROJECT_ROOT / "queue" / "topics.json"

    # MISTERIX Shorts: vertical format
    voice: str = "it-IT-DiegoNeural"
    width: int = 1080
    height: int = 1920
    fps: int = 30
    target_len_s: int = 45

    # LLM providers
    gemini_api_key: str | None = Field(default=None)
    groq_api_key: str | None = Field(default=None)
    cerebras_api_key: str | None = Field(default=None)

    # Cloudflare: paid fallback disabled by default
    cloudflare_api_token: str | None = Field(default=None)
    cloudflare_account_id: str | None = Field(default=None)
    cloudflare_budget_cents: int = 0

    # Image providers
    # Pollinations is keyless; availability is not guaranteed.

    # Assets
    pixabay_api_key: str | None = Field(default=None)
    pexels_api_key: str | None = Field(default=None)
    freesound_api_key: str | None = Field(default=None)

    # YouTube OAuth: not configured
    yt_client_id: str | None = Field(default=None)
    yt_client_secret: str | None = Field(default=None)
    yt_refresh_token: str | None = Field(default=None)

    def run_dir(self, run_id: str) -> Path:
        return self.runs_dir / run_id

    def run_json_path(self, run_id: str) -> Path:
        return self.run_dir(run_id) / "run.json"

    def assets_dir(self, run_id: str) -> Path:
        return self.run_dir(run_id) / "assets"

    def manifest_path(self) -> Path:
        return self.runs_dir / "manifest.json"


def load_config() -> Config:
    return Config()
