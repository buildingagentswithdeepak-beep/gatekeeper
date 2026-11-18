"""Settings (SPEC §9 environment, §11 secrets via .env). Env prefix GATEKEEPER_."""

from __future__ import annotations

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="GATEKEEPER_", env_file=".env", extra="ignore")

    # §7 / §4.4.5: hard daily cap, configurable 5-10 (validated range).
    daily_cap: int = Field(default=5, ge=5, le=10)
    # §4.3 shortlist rule threshold (default 7).
    shortlist_threshold: int = Field(default=7, ge=1, le=10)
    # §4.4 approval TTL (default 48h).
    approval_ttl_hours: float = Field(default=48.0, gt=0)
    # §13 crash-mid-submission: SUBMITTING older than this is swept to FAILED (no refund).
    stuck_submitting_minutes: int = Field(default=15, gt=0)

    data_dir: str = "data"
    owner_chat_id: int | None = None

    # §4.3 LLM endpoint: OpenAI-compatible base_url + model. The key is env-only, never stored.
    llm_base_url: str | None = None
    llm_model: str | None = None

    @property
    def ledger_path(self) -> str:
        return f"{self.data_dir}/gatekeeper.sqlite3"

    @property
    def checkpoint_path(self) -> str:
        return f"{self.data_dir}/checkpoints.sqlite3"
