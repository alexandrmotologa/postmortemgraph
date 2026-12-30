"""Runtime configuration and validation helpers."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

WORKSPACE_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{3,63}$")
INCIDENT_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{3,63}$")
ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


@dataclass(frozen=True)
class Settings:
    supabase_url: str
    supabase_anon_key: str
    sqlite_path: str
    default_timezone: str
    llm_api_key: str
    llm_base_url: str
    llm_model: str
    cors_origins: tuple[str, ...]
    rate_limit_per_min: int
    max_transcript_chars: int
    log_level: str

    @property
    def storage_backend(self) -> str:
        if self.supabase_url and self.supabase_anon_key:
            return "supabase"
        return "sqlite"

    @property
    def llm_enabled(self) -> bool:
        return bool(self.llm_api_key and self.llm_base_url.startswith("https://"))


def _parse_int(name: str, default: int, minimum: int, maximum: int) -> int:
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    try:
        value = int(raw)
    except ValueError:
        return default
    return max(minimum, min(maximum, value))


def load_settings() -> Settings:
    raw_origins = os.getenv(
        "POSTMORTEMGRAPH_CORS_ORIGINS",
        "http://localhost:3000,http://127.0.0.1:3000",
    )
    origins = tuple(item.strip() for item in raw_origins.split(",") if item.strip())

    sqlite_default = str(Path("postmortemgraph.db"))
    if os.getenv("VERCEL") == "1":
        sqlite_default = "/tmp/postmortemgraph.db"

    return Settings(
        supabase_url=os.getenv("SUPABASE_URL", "").strip().rstrip("/"),
        supabase_anon_key=os.getenv("SUPABASE_ANON_KEY", "").strip(),
        sqlite_path=os.getenv("POSTMORTEMGRAPH_SQLITE_PATH", sqlite_default).strip() or sqlite_default,
        default_timezone=os.getenv("POSTMORTEMGRAPH_DEFAULT_TZ", "UTC").strip() or "UTC",
        llm_api_key=os.getenv("LLM_API_KEY", "").strip(),
        llm_base_url=os.getenv("LLM_BASE_URL", "https://api.openai.com/v1").strip().rstrip("/"),
        llm_model=os.getenv("LLM_MODEL", "gpt-4o-mini").strip() or "gpt-4o-mini",
        cors_origins=origins,
        rate_limit_per_min=_parse_int("POSTMORTEMGRAPH_RATE_LIMIT_PER_MIN", 60, 5, 600),
        max_transcript_chars=_parse_int("POSTMORTEMGRAPH_MAX_TRANSCRIPT_CHARS", 25000, 1000, 50000),
        log_level=os.getenv("LOG_LEVEL", "INFO").strip().upper() or "INFO",
    )


def normalize_workspace_id(raw: str | None) -> str:
    candidate = (raw or "default-sre-workspace").strip().lower()
    if WORKSPACE_ID_RE.match(candidate):
        return candidate
    raise ValueError("Invalid workspace identifier. Use 4-64 lowercase alphanumeric, dash, or underscore characters.")
