"""Gemini client (Google AI Studio / Gemini API, REST via httpx).

search_and_extract is three steps, because the free tier has no Google Search grounding quota:
  1) plan:    Gemini proposes news-search queries for the research brief (structured output);
  2) search:  OUR code runs them against public news feeds (app/search.py) and streams each query and
              its result count to the live view;
  3) extract: Gemini turns the search results into the typed result (structured output).
Every URL from step 2 is the grounding whitelist: the model never "finds" a source itself, so a signal
whose source_url isn't in that list is a hallucination and gets dropped in the scoring stage.
"""

from __future__ import annotations

import asyncio
import copy
import json
import re
import time
from collections import deque
from typing import Any

import httpx
from pydantic import BaseModel, ValidationError

from ..config import Settings
from ..search import SearchHit, news_search
from .base import LLMContext, SourceRef, T, Tier, render_prompt

API = "https://generativelanguage.googleapis.com/v1beta/models"
REQUEST_TIMEOUT_S = 60  # a model that needs longer than this is congested; another model is faster
COOLDOWN_S = 120  # skip a model that just timed out / was overloaded, unless nothing else is left
CHAIN_PASSES = 2
BUSY_RETRY_S = 3.0
CHAIN_PAUSE_S = 8.0
RETRY_STATUSES = {429, 500, 503, 504}
# Waits between retries. Rate limits are per minute on the free tier, so give a full window time to reset;
# a model-provided RetryInfo delay is respected as a minimum.
BACKOFF_S = (10, 20, 30)


class RateLimiter:
    """Client-side pacing shared by every run in this process: at most `rpm` Gemini calls in any 60 s.
    Live finding: 3 parallel runs fire ~70 calls/min, the free tier allows ~15, and runs failed on 429s.
    Pacing turns that into a visible wait instead of a failure. No lock needed: check-and-record has no
    `await` in between, so it's atomic on the event loop."""

    def __init__(self, rpm: int):
        self.rpm = rpm
        self.calls: deque[float] = deque()

    def _prune(self, now: float) -> None:
        while self.calls and now - self.calls[0] >= 60:
            self.calls.popleft()

    async def acquire(self, ctx: LLMContext, task: str) -> None:
        announced = False
        while True:
            now = time.monotonic()
            self._prune(now)
            if len(self.calls) < self.rpm:
                self.calls.append(now)
                return
            wait = 60 - (now - self.calls[0]) + 0.25
            if not announced:
                await ctx.log(
                    f"[{task}] Pacing to stay within the free-tier limit ({self.rpm} calls/min) — "
                    f"waiting {wait:.0f}s"
                )
                announced = True
            await asyncio.sleep(wait)


_limiters: dict[int, RateLimiter] = {}

# Free-tier daily quotas are per model. When one is used up, remember it (until Gemini's reset hint) and go
# straight to the next model instead of burning retries. Live finding: after a day of testing,
# gemini-3.5-flash-lite hit "requests per day exceeded" while other models still had their full quota.
_exhausted_until: dict[str, float] = {}
# Short-term: a model that just timed out or returned 503 is tried last for COOLDOWN_S (live: 3-flash-preview
# answered tiny prompts in 3 s but hung for the full timeout on real ones, again and again).
_cooling_until: dict[str, float] = {}


def _daily_quota_hit(body: dict) -> float | None:
    """Seconds until reset if this 429 is a per-day quota (not a per-minute one), else None."""
    details = (body.get("error") or {}).get("details", [])
    per_day = any(
        "PerDay" in (v.get("quotaId") or "") for d in details for v in d.get("violations", []) or []
    )
    if not per_day:
        return None
    for d in details:
        if m := re.match(r"([\d.]+)s", d.get("retryDelay", "") or ""):
            return float(m.group(1))
    return 6 * 3600.0


def limiter_for(rpm: int) -> RateLimiter:
    """One limiter per process (and rpm setting), shared across all concurrent runs."""
    if rpm not in _limiters:
        _limiters[rpm] = RateLimiter(rpm)
    return _limiters[rpm]


MAX_HITS = 60
_BLOCKED_FINISH = {
    "SAFETY",
    "PROHIBITED_CONTENT",
    "BLOCKLIST",
    "SPII",
    "RECITATION",
    "MALFORMED_FUNCTION_CALL",
}


class ModelStopped(RuntimeError):
    """Gemini ended without a usable answer (safety block, truncation, every model unavailable)."""


class SearchPlan(BaseModel):
    queries: list[str]


def to_gemini_schema(schema: dict) -> dict:
    """Pydantic JSON schema -> self-contained schema for `responseJsonSchema` ($refs inlined, no titles)."""
    defs = schema.get("$defs", {})

    def walk(node: Any) -> Any:
        if isinstance(node, dict):
            if "$ref" in node:
                return walk(copy.deepcopy(defs[node["$ref"].split("/")[-1]]))
            out = {}
            for k, v in node.items():
                if k == "properties":  # keys here are FIELD names (e.g. a job `title`), never strip them
                    out[k] = {name: walk(sub) for name, sub in v.items()}
                elif k not in ("$defs", "title", "default"):
                    out[k] = walk(v)
            return out
        if isinstance(node, list):
            return [walk(v) for v in node]
        return node

    return walk(schema)


def _extract_json(text: str) -> str:
    fenced = re.search(r"```(?:json)?\s*(.*?)```", text, re.DOTALL)
    if fenced:
        return fenced.group(1)
    start, end = text.find("{"), text.rfind("}")
    return text[start : end + 1] if start != -1 else text


def _retry_delay(body: dict, attempt: int) -> float:
    """Never retry sooner than our own schedule, nor sooner than Gemini asks (live: it said "0s" and the
    immediate retry was wasted)."""
    ours = BACKOFF_S[min(attempt, len(BACKOFF_S) - 1)]
    for d in (body.get("error") or {}).get("details", []):
        if d.get("@type", "").endswith("RetryInfo") and (
            m := re.match(r"([\d.]+)s", d.get("retryDelay", ""))
        ):
            return min(max(float(m.group(1)), ours), 45.0)
    return ours


def format_hits(hits: list[SearchHit]) -> str:
    lines = []
    for i, h in enumerate(hits, 1):
        meta = " · ".join(x for x in (h.published, h.publisher) if x)
        lines.append(f"[{i}] {h.title}" + (f" ({meta})" if meta else ""))
        if h.snippet:
            lines.append(f"    {h.snippet[:400]}")
        lines.append(f"    URL: {h.url}")
    return "\n".join(lines) or "(no results)"


class GeminiLLM:
    name = "gemini"

    def __init__(self, settings: Settings):
        if not settings.gemini_api_key:
            raise RuntimeError("LLM_PROVIDER=gemini requires GEMINI_API_KEY")
        self.s = settings
        self.http = httpx.AsyncClient(timeout=REQUEST_TIMEOUT_S)
        self.limiter = limiter_for(settings.gemini_rpm)

    def _models(self, tier: Tier) -> list[str]:
        """Preferred model first, then the other tier, then the configured fallbacks (each free model has its
        own daily quota). Models whose daily quota is used up are skipped until their reset."""
        first, second = (
            (self.s.gemini_model_smart, self.s.gemini_model_fast)
            if tier == "smart"
            else (self.s.gemini_model_fast, self.s.gemini_model_smart)
        )
        chain = list(dict.fromkeys([first, second, *self.s.gemini_fallback_models]))
        now = time.time()
        usable = [m for m in chain if _exhausted_until.get(m, 0) <= now]
        # healthy models first, cooling-down ones after (still tried rather than failing outright)
        return sorted(usable, key=lambda m: _cooling_until.get(m, 0) > now)

    # ---------------------------------------------------------------------------------- core call
    async def _generate(self, task: str, prompt: str, schema: dict, ctx: LLMContext, tier: Tier) -> str:
        body = {
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {
                "responseMimeType": "application/json",
                "responseJsonSchema": schema,
                "maxOutputTokens": 16000,
            },
        }
        last_error, status = "no attempt made", None
        # Overloaded / timed-out models are usually fine again a minute later (unlike a used-up daily quota),
        # so if every model fails once, pause briefly and go through the chain one more time.
        for pass_no in range(CHAIN_PASSES):
            models = self._models(tier)
            if not models or status == 400:
                break
            if pass_no:
                await ctx.log(f"[{task}] All models busy — trying again in {CHAIN_PAUSE_S:.0f}s")
                await asyncio.sleep(CHAIN_PAUSE_S)
            result = await self._try_models(task, models, body, ctx)
            if isinstance(result, str):
                return result
            last_error, status = result
        if not self._models(tier):
            soonest = min(_exhausted_until.values(), default=time.time()) - time.time()
            raise ModelStopped(
                f"[{task}] Gemini's free daily quota is used up on every configured model (resets in "
                f"~{max(soonest, 0) / 3600:.0f}h). Use the recorded demo runs: CACHE_DIR=data/demo_cassettes "
                "LLM_CACHE=replay AS_OF=2026-11-30"
            )
        raise ModelStopped(f"[{task}] Gemini unavailable — {last_error}")

    async def _try_models(
        self, task: str, models: list[str], body: dict, ctx: LLMContext
    ) -> str | tuple[str, int | None]:
        """One pass over the model chain: the response text on success, else (last_error, last_status)."""
        last_error, status = "no attempt made", None
        for i, model in enumerate(models):
            if status == 400:
                break  # a bad request won't succeed on another model either
            for attempt in range(len(BACKOFF_S) + 1):
                await self.limiter.acquire(ctx, task)
                try:
                    r = await self.http.post(
                        f"{API}/{model}:generateContent",
                        headers={"x-goog-api-key": self.s.gemini_api_key},
                        json=body,
                    )
                except httpx.TimeoutException:
                    _cooling_until[model] = time.time() + COOLDOWN_S
                    status, last_error = None, f"{model} timed out after {REQUEST_TIMEOUT_S}s"
                    await ctx.log(f"[{task}] {last_error}; trying next model")
                    break  # a hung model rarely recovers within the stage budget: fall back instead
                status = r.status_code
                if status == 200:
                    return self._text(task, model, r.json(), ctx)  # str = success
                data = r.json() if r.content else {}
                last_error = (
                    f"{model} HTTP {r.status_code}: {(data.get('error') or {}).get('message', '')[:120]}"
                )
                if status == 429 and (reset_s := _daily_quota_hit(data)) is not None:
                    _exhausted_until[model] = time.time() + reset_s
                    nxt = models[i + 1] if i + 1 < len(models) else None
                    await ctx.log(
                        f"[{task}] Daily free quota for {model} is used up (resets in ~{reset_s / 3600:.0f}h)"
                        + (f" — switching to {nxt}" if nxt else "")
                    )
                    break
                if r.status_code not in RETRY_STATUSES or attempt == len(BACKOFF_S):
                    break
                if status != 429 and attempt >= 1:
                    _cooling_until[model] = time.time() + COOLDOWN_S
                    # An overloaded model (503) tends to stay overloaded: after one quick retry, move on to
                    # the next model. (Live: 3.1-flash-lite stayed "busy" for minutes; a run took 5.5 min.)
                    nxt = models[i + 1] if i + 1 < len(models) else None
                    if nxt:
                        await ctx.log(f"[{task}] {model} is overloaded — switching to {nxt}")
                    break
                wait = _retry_delay(data, attempt) if status == 429 else BUSY_RETRY_S
                reason = "rate-limited" if status == 429 else "busy"
                await ctx.log(f"[{task}] Gemini {reason} ({status}) — retrying in {wait:.0f}s")
                await asyncio.sleep(wait)
        return last_error, status

    def _text(self, task: str, model: str, data: dict, ctx: LLMContext) -> str:
        u = data.get("usageMetadata") or {}
        ctx.add_usage(
            model,
            u.get("promptTokenCount", 0),
            u.get("candidatesTokenCount", 0) + u.get("thoughtsTokenCount", 0),
        )
        if block := (data.get("promptFeedback") or {}).get("blockReason"):
            raise ModelStopped(f"[{task}] Gemini blocked the prompt ({block})")
        cand = (data.get("candidates") or [{}])[0]
        finish = cand.get("finishReason")
        if finish == "MAX_TOKENS":
            raise ModelStopped(f"[{task}] Gemini output hit the token limit and was truncated")
        if finish in _BLOCKED_FINISH:
            raise ModelStopped(f"[{task}] Gemini stopped without an answer ({finish})")
        parts = (cand.get("content") or {}).get("parts") or []
        return "".join(p.get("text", "") for p in parts if not p.get("thought"))

    # ------------------------------------------------------------------------------- structured
    async def complete_json(
        self, task: str, prompt: str, schema: type[T], ctx: LLMContext, tier: Tier = "fast"
    ) -> T:
        js = to_gemini_schema(schema.model_json_schema())
        text = await self._generate(task, prompt, js, ctx, tier)
        try:
            return schema.model_validate_json(_extract_json(text))
        except ValidationError as e:
            # One repair attempt; anything beyond that should surface as a stage failure.
            await ctx.log(f"[{task}] invalid JSON from model, retrying once")
            repair = (
                f"{prompt}\n\nYour previous answer was:\n{text}\n\nIt failed validation:\n{e}\n"
                "Return corrected JSON only."
            )
            text = await self._generate(task, repair, js, ctx, tier)
            return schema.model_validate_json(_extract_json(text))

    # --------------------------------------------------------------------------------- research
    async def search_and_extract(
        self,
        task: str,
        prompt: str,
        schema: type[T],
        ctx: LLMContext,
        max_searches: int,
        seed_queries: list[str] | None = None,
    ) -> tuple[T, list[SourceRef]]:
        plan_prompt = render_prompt("search_plan", brief=prompt, max_queries=max_searches)
        plan = await self.complete_json(f"{task}_plan", plan_prompt, SearchPlan, ctx, tier="fast")
        queries: list[str] = []
        for q in (q.strip() for q in [*(seed_queries or []), *plan.queries]):
            if q and q.lower() not in {x.lower() for x in queries}:
                queries.append(q)
        queries = queries[: max_searches + len(seed_queries or [])]

        hits: list[SearchHit] = []
        seen: set[str] = set()
        for query in queries:
            await ctx.log(f"Searching: {query}")
            found = [h for h in await news_search(self.http, query) if h.url not in seen]
            seen.update(h.url for h in found)
            hits.extend(found)
            await ctx.log(f"{len(found)} new results", {"urls": [h.url for h in found]})
        ctx.add_usage("news-search", 0, 0, web_searches=len(queries))
        hits = hits[:MAX_HITS]

        sources = [SourceRef(url=h.url, title=h.title, page_age=h.published) for h in hits]
        await ctx.log(f"Research done — {len(sources)} unique sources. Extracting structure…")
        notes = (
            "RESEARCH BRIEF (context for what matters; NOT evidence):\n"
            f"{prompt}\n\nSEARCH RESULTS (the only evidence you may use):\n{format_hits(hits)}"
        )
        extract_prompt = render_prompt(
            f"{task}_extract",
            notes=notes,
            sources=json.dumps([s.model_dump() for s in sources], indent=1),
        )
        result = await self.complete_json(f"{task}_extract", extract_prompt, schema, ctx, tier="fast")
        return result, sources
