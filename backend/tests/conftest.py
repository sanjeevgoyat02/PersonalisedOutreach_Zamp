import os
import shutil
import sys
from pathlib import Path

import pytest

# Tests never call a real model: a fake LLM replays per-scenario responses (tests/fake_llm.py).
os.environ["LLM_CACHE"] = "off"
os.environ["LLM_PROVIDER"] = "gemini"
os.environ["GEMINI_API_KEY"] = "test-key-not-used"

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import fake_llm


@pytest.fixture(autouse=True)
def _no_real_waits(monkeypatch):
    """Retry/backoff waits are real seconds in production; tests shouldn't sit through them."""
    monkeypatch.setattr("app.llm.gemini_llm.BUSY_RETRY_S", 0)
    monkeypatch.setattr("app.llm.gemini_llm.CHAIN_PAUSE_S", 0)


@pytest.fixture
def tmp_env(tmp_path, monkeypatch):
    """Throwaway DB, pinned date, and the fake LLM wired into the orchestrator."""
    monkeypatch.setenv("DB_PATH", str(tmp_path / "test.db"))
    monkeypatch.setenv("AS_OF", fake_llm.AS_OF)
    monkeypatch.setattr("app.pipeline.orchestrator.build_llm", lambda settings: fake_llm.FakeLLM())
    from app.config import get_settings

    get_settings.cache_clear()
    yield get_settings()
    get_settings.cache_clear()


@pytest.fixture
def fx_env(tmp_env, tmp_path, monkeypatch):
    """Like tmp_env, plus a writable copy of the scenarios so a test can derive a variant."""
    fx = tmp_path / "scenarios"
    shutil.copytree(fake_llm.FIXTURES_DIR, fx)
    monkeypatch.setattr(fake_llm, "ACTIVE_DIR", fx)
    return tmp_env
