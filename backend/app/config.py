from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent
REPO_DIR = BACKEND_DIR.parent
DEFAULT_DB_PATH = BACKEND_DIR / "data" / "safesignal.db"


class Settings(BaseSettings):
    """Runtime configuration, read from environment or a .env file.

    Every variable uses the ``SAFESIGN_`` prefix, e.g. ``SAFESIGN_LLM_ENABLED``.
    """

    model_config = SettingsConfigDict(
        env_prefix="SAFESIGN_",
        env_file=(str(REPO_DIR / ".env"), str(BACKEND_DIR / ".env")),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "SafeSignal AI"
    app_version: str = "0.1.0"
    environment: str = "development"
    api_prefix: str = "/api"
    database_url: str = f"sqlite:///{DEFAULT_DB_PATH.as_posix()}"
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    seed_on_startup: bool = False
    enable_demo_endpoints: bool = True

    # LLM (OpenAI-compatible chat completions). Disabled by default: the full
    # pipeline works with deterministic extraction when no model is configured.
    llm_enabled: bool = False
    llm_base_url: str = "https://api.openai.com/v1"
    llm_api_key: str = ""
    llm_model: str = "gpt-4o-mini"
    llm_timeout_seconds: float = 20.0
    llm_max_retries: int = 1
    llm_temperature: float = 0.0
    llm_json_mode: bool = True
    llm_store_raw_response: bool = False

    # Duplicate detection thresholds (deterministic).
    dedupe_auto_merge_threshold: float = 0.86
    dedupe_review_threshold: float = 0.62
    dedupe_min_text_similarity_for_review: float = 0.28
    dedupe_radius_meters: float = 400.0
    dedupe_window_minutes: float = 90.0
    dedupe_min_text_similarity_for_merge: float = 0.30

    # Guardrails: these are intentionally not configurable to "true".
    autonomous_dispatch_enabled: bool = False
    traffic_control_enabled: bool = False

    @property
    def resolved_database_url(self) -> str:
        url = self.database_url.strip()
        if url.startswith("sqlite:///") and ":memory:" not in url:
            path = Path(url.replace("sqlite:///", "", 1))
            path.parent.mkdir(parents=True, exist_ok=True)
        return url

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def llm_configured(self) -> bool:
        return bool(self.llm_enabled and self.llm_base_url and self.llm_model)

    @property
    def llm_requires_api_key(self) -> bool:
        host = self.llm_base_url.lower()
        return not any(local in host for local in ("localhost", "127.0.0.1", "host.docker.internal"))


@lru_cache
def get_settings() -> Settings:
    return Settings()
