"""Runtime configuration. Everything is driven by env vars (see .env.example)."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]  # repo root
DEFAULT_FALLBACKS = "gemini-3.1-flash-lite,gemini-3.1-flash-lite-preview,gemini-3-flash-preview"


def _load_dotenv(path: Path) -> None:
    """Tiny .env loader so we don't need python-dotenv. Real env vars win."""
    if not path.exists():
        return
    for raw in path.read_text().splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        value = re.split(r"\s+#", value, maxsplit=1)[0]  # allow `KEY=value   # inline comment`
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


_load_dotenv(ROOT / ".env")


def _path(env: str, default: Path) -> Path:
    value = os.getenv(env)
    return Path(value) if value else default


@dataclass(frozen=True)
class Settings:
    # Which live provider: "anthropic" (Claude + server-side web search) or "gemini" (Gemini + news search)
    llm_provider: str
    anthropic_api_key: str | None
    model_smart: str  # research + drafting
    model_fast: str  # extraction, scoring, QA judging
    web_search_tool_type: str
    max_searches_resolve: int
    max_searches_research: int
    # LLM response cache: off | auto (read if present, else call + write) | replay (cache only, fail on miss)
    llm_cache: str
    cache_dir: Path
    db_path: Path
    seller_profile_path: Path
    demo_prospects_path: Path
    frontend_dist: Path
    stage_timeout_s: int
    max_qa_revisions: int
    # Pin "today" (YYYY-MM-DD) for live runs. Set it when recording AND replaying demo cassettes.
    as_of: str | None = None
    # Shared password for a deployed demo; unset = no gate (local dev).
    demo_password: str | None = None
    gemini_api_key: str | None = None
    gemini_model_smart: str = "gemini-3.5-flash-lite"
    gemini_model_fast: str = "gemini-3.5-flash-lite"
    # Client-side cap on Gemini calls per minute, shared by all runs (free tier allows ~15; measured).
    gemini_rpm: int = 14
    # Tried in order after the smart/fast models; each free model has its own daily quota. Slowest last
    # (3-flash-preview hung on real-sized prompts on 2026-11-30).
    gemini_fallback_models: tuple[str, ...] = tuple(DEFAULT_FALLBACKS.split(","))
    # Replay pacing: recorded progress lines are re-shown this far apart so a replayed run looks live.
    replay_delay_ms: int = 300
    max_concurrent_live_runs: int = 3


@lru_cache
def get_settings() -> Settings:
    return Settings(
        llm_provider=os.getenv("LLM_PROVIDER", "gemini").lower(),
        anthropic_api_key=os.getenv("ANTHROPIC_API_KEY") or None,
        model_smart=os.getenv("MODEL_SMART", "claude-sonnet-5-5"),
        model_fast=os.getenv("MODEL_FAST", "claude-haiku-5-5"),
        web_search_tool_type=os.getenv("WEB_SEARCH_TOOL_TYPE", "web_search_20260209"),
        max_searches_resolve=int(os.getenv("MAX_SEARCHES_RESOLVE", "3")),
        max_searches_research=int(os.getenv("MAX_SEARCHES_RESEARCH", "6")),
        llm_cache=os.getenv("LLM_CACHE", "auto").lower(),
        cache_dir=_path("CACHE_DIR", ROOT / "data" / "llm_cache"),
        db_path=_path("DB_PATH", ROOT / "data" / "hookline.db"),
        seller_profile_path=_path("SELLER_PROFILE", ROOT / "config" / "seller_profile.yaml"),
        demo_prospects_path=_path("DEMO_PROSPECTS", ROOT / "config" / "demo_prospects.yaml"),
        frontend_dist=_path("FRONTEND_DIST", ROOT / "frontend" / "dist"),
        stage_timeout_s=int(os.getenv("STAGE_TIMEOUT_S", "300")),
        max_qa_revisions=int(os.getenv("MAX_QA_REVISIONS", "1")),
        as_of=os.getenv("AS_OF") or None,
        demo_password=os.getenv("DEMO_PASSWORD") or None,
        gemini_api_key=os.getenv("GEMINI_API_KEY") or None,
        gemini_model_smart=os.getenv("GEMINI_MODEL_SMART", "gemini-3.5-flash-lite"),
        gemini_model_fast=os.getenv("GEMINI_MODEL_FAST", "gemini-3.5-flash-lite"),
        gemini_rpm=int(os.getenv("GEMINI_RPM", "14")),
        gemini_fallback_models=tuple(
            m.strip() for m in os.getenv("GEMINI_FALLBACK_MODELS", DEFAULT_FALLBACKS).split(",") if m.strip()
        ),
        replay_delay_ms=int(os.getenv("REPLAY_DELAY_MS", "300")),
        max_concurrent_live_runs=int(os.getenv("MAX_CONCURRENT_LIVE_RUNS", "3")),
    )
