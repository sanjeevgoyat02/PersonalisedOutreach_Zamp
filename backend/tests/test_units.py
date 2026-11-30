from datetime import UTC, datetime

from app.pipeline.stages.score import canon_url, recency_score, rule_sensitivity
from app.seller import normalise_company

NOW = datetime(2026, 11, 25, tzinfo=UTC)


def test_recency_half_life():
    r, stale, age = recency_score("2026-08-27", NOW)
    assert age == 90 and abs(r - 0.5) < 0.01 and not stale


def test_recency_stale_and_unknown():
    assert recency_score("2025-01-01", NOW)[1] is True
    assert recency_score(None, NOW)[0] == 0.3
    assert recency_score("not a date", NOW)[0] == 0.3


def test_rule_sensitivity():
    assert rule_sensitivity({"type": "layoffs", "summary": "x"}) == "avoid"
    assert rule_sensitivity({"type": "press", "summary": "CEO resigned amid probe"}) == "caution"
    assert rule_sensitivity({"type": "funding", "summary": "Raised $10M"}) == "none"


def test_canon_url():
    assert canon_url("https://www.Example.com/a/b/") == canon_url("http://example.com/a/b")


def test_normalise_company():
    assert normalise_company("Paylane, Inc.") == normalise_company("paylane")


def test_leak_terms_fall_back_to_generic_vocabulary():
    from app.pipeline.stages.qa import leak_terms

    assert "layoff" in leak_terms({"type": "layoffs"})
    generic = leak_terms({"type": "press"})
    assert "stepping down" in generic and "layoff" in generic and "lawsuit" in generic


def test_fake_llm_variant_keys_most_specific_first():
    from fake_llm import FakeLLM as MockLLM

    st = {"target": {"candidate_id": "c2"}, "hook_choice": {"primary": {"signal_ids": ["s1", "s3"]}}}
    assert MockLLM.variant_keys("draft", st) == ["draft@c2", "draft@hook:s1+s3", "draft"]
    assert MockLLM.variant_keys("research", st) == ["research@c2", "research"]
    assert MockLLM.variant_keys("research", {}) == ["research"]


def test_run_date_is_pinned_for_replay(tmp_env, monkeypatch):
    """Cassettes embed the run date; a run must keep one fixed date (AS_OF env, else the start day)."""
    from app.config import get_settings
    from app.models import ProspectInput
    from app.pipeline.context import RunContext

    monkeypatch.setenv("AS_OF", "2026-11-20")
    get_settings.cache_clear()
    s = get_settings()
    kw = {"run_id": "x", "prospect": ProspectInput(full_name="Ab", company="C"), "seller": None, "llm": None,
              "settings": s, "db": None, "bus": None}  # fmt: skip
    ctx = RunContext(state={}, **kw)
    assert ctx.now.date().isoformat() == "2026-11-20" and ctx.state["as_of"] == "2026-11-20"
    assert RunContext(state={"as_of": "2026-05-05"}, **kw).now.month == 5  # resume keeps date


def test_live_client_rejects_refusal_and_truncation():
    import pytest

    from app.llm.anthropic_llm import ModelStopped, _check_stop

    class R:
        def __init__(self, reason):
            self.stop_reason, self.stop_details = reason, None

    _check_stop(R("end_turn"), "t")
    for reason in ("refusal", "max_tokens"):
        with pytest.raises(ModelStopped):
            _check_stop(R(reason), "t")


def test_dotenv_strips_inline_comments(tmp_path, monkeypatch):
    from app.config import _load_dotenv

    monkeypatch.delenv("HL_TEST_MODE", raising=False)
    monkeypatch.delenv("HL_TEST_URL", raising=False)
    (tmp_path / ".env").write_text("HL_TEST_MODE=mock    # mock | live\nHL_TEST_URL=http://a.example/#frag\n")
    _load_dotenv(tmp_path / ".env")
    import os

    assert os.environ["HL_TEST_MODE"] == "mock" and os.environ["HL_TEST_URL"] == "http://a.example/#frag"


def test_sensitive_headline_safety_net():
    """EC3 live finding: the extractor skipped Canva's layoff headline; code must add it back."""
    from app.llm.base import SourceRef
    from app.models import RawSignal
    from app.pipeline.stages.research import sensitive_headlines_missed

    now = datetime(2026, 11, 30, tzinfo=UTC)
    sources = [
        SourceRef(url="https://a.example/1", title="Canva cuts 1,200 jobs as AI reshapes sector - Proactive",
                  page_age="2026-11-03"),
        SourceRef(url="https://a.example/2", title="Canva layoffs: 22% employees to exit - People Matters",
                  page_age="2026-11-03"),  # same type: one is enough
        SourceRef(url="https://a.example/3", title="Rival Corp sued by regulator", page_age="2026-11-01"),  # other co
        SourceRef(url="https://a.example/4", title="Canva hit by lawsuit", page_age="2024-01-01"),  # too old
        SourceRef(url="https://a.example/5", title="Canva acquires Ortto", page_age="2026-04-09"),  # not sensitive
        SourceRef(url="https://a.example/6", title="Canvas hack: what families need to do", page_age="2026-11-20"),
    ]  # fmt: skip
    already = [RawSignal(type="expansion", level="company", summary="x", source_url="https://a.example/5")]
    added = sensitive_headlines_missed(already, sources, "Canva", now)
    assert [(s.type, s.source_url) for s in added] == [("layoffs", "https://a.example/1")]
    assert (
        added[0].summary == "Canva cuts 1,200 jobs as AI reshapes sector"
        and added[0].published_date == "2026-11-03"
    )
    # nothing added when the extractor already reported a layoffs signal
    reported = [RawSignal(type="layoffs", level="company", summary="y", source_url="https://a.example/2")]
    assert sensitive_headlines_missed(reported, sources, "Canva", now) == []


def test_title_compatibility_only_judges_finance_titles():
    from app.pipeline.stages.resolve import titles_compatible

    assert not titles_compatible("CFO", "Senior Attorney")  # live: "David Kim, CFO, Atlas"
    assert titles_compatible("CFO", "Chief Financial Officer")
    assert titles_compatible("Finance Director", "Director of Finance")
    assert titles_compatible("VP Finance", "Controller")
    assert titles_compatible("CEO", "Senior Attorney")  # not a finance persona: rep's call
    assert titles_compatible(None, "Senior Attorney") and titles_compatible("CFO", None)


def test_placeholder_proof_points_never_reach_the_model():
    from app.seller import SellerProfile

    base = {k: "x" for k in ("company", "product", "one_liner", "sender_name", "sender_title", "tone", "cta")}
    s = SellerProfile(**base, value_props=[], target_personas=[], pains_we_solve=[], relevant_signal_types=[],
                      proof_points=["[placeholder] 9 days to 2", "Real: Acme cut close by 3 days"])  # fmt: skip
    block = s.as_prompt_block()
    assert "9 days to 2" not in block and "Acme cut close" in block


def test_same_company_loose_match():
    from app.seller import same_company

    assert same_company("Goodyear", "The Goodyear Tire & Rubber Company")  # live false role change
    assert same_company("Snowflake", "Snowflake Inc.")
    assert not same_company("Enbridge", "Suncor Energy")
    assert not same_company("Snowflake", "ClickHouse")
    assert not same_company("The Company", "Acme")  # filler-only names never match


def test_cache_records_and_replays_live_progress(tmp_path):
    """Replay must show the same progress as the live run (search queries etc.), not a blank stage."""
    import asyncio

    from app.llm.base import SourceRef
    from app.llm.cache import CachedLLM, CacheMiss
    from app.models import SignalBatch

    class Inner:
        name = "inner"
        calls = 0

        async def search_and_extract(self, task, prompt, schema, ctx, max_searches, seed_queries=None):
            Inner.calls += 1
            await ctx.log("Searching: Acme layoffs")
            await ctx.log("3 new results", {"urls": ["https://a.example"]})
            return schema(signals=[]), [SourceRef(url="https://a.example")]

    class Ctx:
        stage = "research"

        def __init__(self):
            self.lines = []

        async def log(self, m, d=None):
            self.lines.append(m)

        def add_usage(self, *a, **k):
            pass

    rec_ctx, rep_ctx = Ctx(), Ctx()
    asyncio.run(
        CachedLLM(Inner(), tmp_path, "auto").search_and_extract("research", "p", SignalBatch, rec_ctx, 3)
    )
    _, src = asyncio.run(
        CachedLLM(Inner(), tmp_path, "replay").search_and_extract("research", "p", SignalBatch, rep_ctx, 3)
    )
    assert Inner.calls == 1  # replay never calls the model
    assert rep_ctx.lines[1:] == rec_ctx.lines == ["Searching: Acme layoffs", "3 new results"]
    assert src[0].url == "https://a.example"
    try:
        asyncio.run(
            CachedLLM(Inner(), tmp_path, "replay").search_and_extract(
                "research", "other", SignalBatch, Ctx(), 3
            )
        )
        raise AssertionError("expected a cache miss")
    except CacheMiss:
        pass


def test_future_start_date_is_announced_not_joined():
    from app.pipeline.stages.resolve import is_future

    assert is_future("2026-12-01", "2026-11-30")  # announced, effective tomorrow
    assert is_future("2027-01", "2026-11-30")
    assert not is_future("2026-11-30", "2026-11-30")
    assert not is_future("2026-09", "2026-11-30")
    assert not is_future("September 2026", "2026-11-30")  # not ISO: don't guess
    assert not is_future(None, "2026-11-30")
