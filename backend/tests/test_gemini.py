"""Gemini client + news search, offline: every HTTP call goes to an httpx.MockTransport."""

import asyncio
import json

import httpx
import pytest

from app.llm.gemini_llm import GeminiLLM, ModelStopped, to_gemini_schema
from app.models import Resolution, SignalBatch
from app.search import _bing_url, _parse

BING_RSS = b"""<rss><channel>
<item><title>Acme raises $40M Series B</title>
<link>http://www.bing.com/news/apiclick.aspx?ref=FexRss&amp;url=https%3a%2f%2facme.example%2fseries-b</link>
<description>Acme Corp raised $40M to expand into Europe.</description>
<pubDate>Tue, 22 Sep 2026 06:05:00 GMT</pubDate></item>
</channel></rss>"""
GOOGLE_RSS = b"""<rss><channel>
<item><title>Acme raises $40M Series B - TechNews</title><link>https://news.google.com/rss/articles/abc</link>
<pubDate>Wed, 23 Sep 2026 07:00:00 GMT</pubDate><source url="https://technews.example">TechNews</source></item>
<item><title>Acme CFO Jane Doe on scaling finance - FinPod</title><link>https://news.google.com/rss/articles/def</link>
<pubDate>Thu, 01 Oct 2026 07:00:00 GMT</pubDate><source url="https://finpod.example">FinPod</source></item>
</channel></rss>"""


class Ctx:
    stage, scenario = "research", None

    def __init__(self):
        self.logs, self.usage = [], []

    async def log(self, message, data=None):
        self.logs.append(message)

    def add_usage(self, model, i, o, web_searches=0):
        self.usage.append((model, i, o, web_searches))


def _gemini_reply(obj, finish="STOP"):
    return {
        "candidates": [{"content": {"parts": [{"text": json.dumps(obj)}]}, "finishReason": finish}],
        "usageMetadata": {"promptTokenCount": 10, "candidatesTokenCount": 5},
    }


def _client(settings, handler):
    llm = GeminiLLM(settings)
    llm.http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    return llm


@pytest.fixture
def gsettings(tmp_env, monkeypatch):
    from dataclasses import replace

    from app.llm import gemini_llm

    gemini_llm._exhausted_until.clear()
    gemini_llm._cooling_until.clear()
    return replace(
        tmp_env,
        gemini_api_key="test-key",
        gemini_model_smart="m-smart",
        gemini_model_fast="m-fast",
        gemini_fallback_models=(),
    )


def test_rss_parsing_unwraps_bing_and_keeps_dates():
    assert (
        _bing_url("http://www.bing.com/news/apiclick.aspx?url=https%3a%2f%2fa.example%2fx")
        == "https://a.example/x"
    )
    [hit] = _parse("bing", BING_RSS)
    assert hit.url == "https://acme.example/series-b" and hit.published == "2026-09-22"
    assert "Europe" in hit.snippet
    g = _parse("google", GOOGLE_RSS)
    assert g[1].publisher == "FinPod" and g[1].published == "2026-10-01"


def test_schema_is_self_contained():
    js = to_gemini_schema(Resolution.model_json_schema())
    assert "$ref" not in json.dumps(js) and "$defs" not in js and "title" not in js
    cand = js["properties"]["candidates"]["items"]
    assert "title" in cand["properties"]  # the job-title FIELD survives; only schema-keyword titles go
    assert "title" not in cand["properties"]["full_name"]


def test_search_and_extract_whitelists_exactly_the_fetched_urls(gsettings):
    calls = []

    def handler(req: httpx.Request):
        calls.append(req.url.host)
        if req.url.host == "www.bing.com":
            return httpx.Response(200, content=BING_RSS)
        if req.url.host == "news.google.com":
            return httpx.Response(200, content=GOOGLE_RSS)
        body = json.loads(req.content)
        prompt = body["contents"][0]["parts"][0]["text"]
        if "planning searches" in prompt:
            return httpx.Response(
                200, json=_gemini_reply({"queries": ['"Jane Doe" Acme', '"jane doe" acme', "Acme"]})
            )
        assert "https://acme.example/series-b" in prompt  # extraction sees the real search results
        return httpx.Response(200, json=_gemini_reply({"signals": [], "research_notes": None}))

    ctx = Ctx()
    _, sources = asyncio.run(
        _client(gsettings, handler).search_and_extract(
            "research", "brief", SignalBatch, ctx, 6, seed_queries=["Acme"]
        )
    )
    urls = {s.url for s in sources}
    assert "https://acme.example/series-b" in urls and "https://news.google.com/rss/articles/def" in urls
    searched = [m for m in ctx.logs if m.startswith("Searching:")]
    assert searched[0] == "Searching: Acme"  # code's seed query runs first; the model's "Acme" is a dupe
    assert len(searched) == 2  # + '"Jane Doe" Acme'; the case-insensitive duplicate is dropped too
    assert ("news-search", 0, 0, 2) in ctx.usage


def test_retries_busy_model_then_falls_back(gsettings, monkeypatch):
    monkeypatch.setattr("app.llm.gemini_llm.BACKOFF_S", (0, 0, 0))
    monkeypatch.setattr("app.llm.gemini_llm._limiters", {})
    seen = []

    def handler(req):
        model = req.url.path.split("/")[-1].split(":")[0]
        seen.append(model)
        if model == "m-smart":
            return httpx.Response(503, json={"error": {"code": 503, "message": "high demand"}})
        return httpx.Response(200, json=_gemini_reply({"queries": ["x"]}))

    from app.llm.gemini_llm import SearchPlan

    ctx = Ctx()
    out = asyncio.run(_client(gsettings, handler).complete_json("t", "p", SearchPlan, ctx, tier="smart"))
    assert out.queries == ["x"] and seen == ["m-smart"] * 2 + ["m-fast"]  # one quick retry, then next model
    assert any("busy (503)" in m for m in ctx.logs)


def test_truncated_or_blocked_output_fails_clearly(gsettings):
    from app.llm.gemini_llm import SearchPlan

    for finish in ("MAX_TOKENS", "SAFETY"):
        llm = _client(gsettings, lambda req, f=finish: httpx.Response(200, json=_gemini_reply({}, finish=f)))
        with pytest.raises(ModelStopped):
            asyncio.run(llm.complete_json("t", "p", SearchPlan, Ctx()))


def test_bad_request_does_not_try_other_models(gsettings, monkeypatch):
    monkeypatch.setattr("app.llm.gemini_llm.CHAIN_PAUSE_S", 0)
    from app.llm.gemini_llm import SearchPlan

    seen = []

    def handler(req):
        seen.append(req.url.path)
        return httpx.Response(400, json={"error": {"code": 400, "message": "bad schema"}})

    with pytest.raises(ModelStopped, match="bad schema"):
        asyncio.run(_client(gsettings, handler).complete_json("t", "p", SearchPlan, Ctx()))
    assert len(seen) == 1


def test_rate_limiter_paces_instead_of_failing(monkeypatch):
    """Live finding: parallel runs exceeded the free tier's ~15 calls/min and failed on 429s."""
    from app.llm import gemini_llm

    clock = {"t": 1000.0}
    slept = []

    async def fake_sleep(s):
        slept.append(s)
        clock["t"] += s

    monkeypatch.setattr(gemini_llm.time, "monotonic", lambda: clock["t"])
    monkeypatch.setattr(gemini_llm.asyncio, "sleep", fake_sleep)
    lim, ctx = gemini_llm.RateLimiter(rpm=3), Ctx()

    async def burst():
        for _ in range(4):
            await lim.acquire(ctx, "t")

    asyncio.run(burst())
    assert len(slept) == 1 and 59 < slept[0] <= 61  # 4th call waits for the window to roll over
    assert any("Pacing" in m for m in ctx.logs)


def test_retry_delay_respects_both_schedules():
    from app.llm.gemini_llm import BACKOFF_S, _retry_delay

    zero = {"error": {"details": [{"@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": "0s"}]}}
    long = {
        "error": {"details": [{"@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": "31s"}]}
    }
    assert _retry_delay(zero, 0) == BACKOFF_S[0]  # "0s" no longer means an instant, wasted retry
    assert _retry_delay(long, 0) == 31
    assert _retry_delay({}, 5) == BACKOFF_S[-1]


DAILY_429 = {
    "error": {
        "code": 429,
        "message": "You exceeded your current quota",
        "details": [
            {"@type": "type.googleapis.com/google.rpc.QuotaFailure",
             "violations": [{"quotaId": "GenerateRequestsPerDayPerProjectPerModel-FreeTier"}]},
            {"@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": "65881s"},
        ],
    }
}  # fmt: skip


def test_daily_quota_switches_model_immediately_and_remembers(gsettings, monkeypatch):
    """Live finding: one model's daily free quota ran out while the fallback models had theirs."""
    from dataclasses import replace

    from app.llm.gemini_llm import SearchPlan

    monkeypatch.setattr("app.llm.gemini_llm._limiters", {})
    s = replace(gsettings, gemini_fallback_models=("m-backup",))
    seen = []

    def handler(req):
        model = req.url.path.split("/")[-1].split(":")[0]
        seen.append(model)
        if model in ("m-fast", "m-smart"):
            return httpx.Response(429, json=DAILY_429)
        return httpx.Response(200, json=_gemini_reply({"queries": ["x"]}))

    ctx = Ctx()
    llm = _client(s, handler)
    assert asyncio.run(llm.complete_json("t", "p", SearchPlan, ctx)).queries == ["x"]
    assert seen == ["m-fast", "m-smart", "m-backup"]  # no retries/backoff on a daily limit
    assert any("Daily free quota for m-fast" in m and "switching to m-smart" in m for m in ctx.logs)
    seen.clear()
    asyncio.run(llm.complete_json("t", "p", SearchPlan, Ctx()))
    assert seen == ["m-backup"]  # exhausted models are skipped until their reset


def test_all_models_out_of_daily_quota_says_what_to_do(gsettings, monkeypatch):
    monkeypatch.setattr("app.llm.gemini_llm.CHAIN_PAUSE_S", 0)
    from app.llm.gemini_llm import SearchPlan

    monkeypatch.setattr("app.llm.gemini_llm._limiters", {})
    llm = _client(gsettings, lambda req: httpx.Response(429, json=DAILY_429))
    with pytest.raises(ModelStopped, match="daily quota is used up.*LLM_CACHE=replay"):
        asyncio.run(llm.complete_json("t", "p", SearchPlan, Ctx()))


def test_busy_chain_gets_a_second_pass(gsettings, monkeypatch):
    """Live: one fallback model overloaded, the other timed out; a moment later they work again."""
    from dataclasses import replace

    from app.llm.gemini_llm import SearchPlan

    monkeypatch.setattr("app.llm.gemini_llm._limiters", {})
    monkeypatch.setattr("app.llm.gemini_llm.CHAIN_PAUSE_S", 0)
    s = replace(gsettings, gemini_fallback_models=("m-backup",))
    calls = []

    def handler(req):
        model = req.url.path.split("/")[-1].split(":")[0]
        calls.append(model)
        if len(calls) <= 6:  # first pass: every model busy (2 tries each)
            return httpx.Response(503, json={"error": {"code": 503, "message": "high demand"}})
        return httpx.Response(200, json=_gemini_reply({"queries": ["ok"]}))

    ctx = Ctx()
    assert asyncio.run(_client(s, handler).complete_json("t", "p", SearchPlan, ctx)).queries == ["ok"]
    assert any("All models busy" in m for m in ctx.logs)


def test_overloaded_model_cools_down_and_is_tried_last(gsettings, monkeypatch):
    from dataclasses import replace

    from app.llm.gemini_llm import SearchPlan

    monkeypatch.setattr("app.llm.gemini_llm._limiters", {})
    s = replace(gsettings, gemini_fallback_models=("m-backup",))
    seen = []

    def handler(req):
        model = req.url.path.split("/")[-1].split(":")[0]
        seen.append(model)
        if model == "m-fast":
            return httpx.Response(503, json={"error": {"code": 503, "message": "high demand"}})
        return httpx.Response(200, json=_gemini_reply({"queries": ["x"]}))

    llm = _client(s, handler)
    asyncio.run(llm.complete_json("t", "p", SearchPlan, Ctx()))
    assert seen == ["m-fast", "m-fast", "m-smart"]
    seen.clear()
    asyncio.run(llm.complete_json("t", "p", SearchPlan, Ctx()))
    assert seen == ["m-smart"]  # the overloaded model is now behind the healthy ones
