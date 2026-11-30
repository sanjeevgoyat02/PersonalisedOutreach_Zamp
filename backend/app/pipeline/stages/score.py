"""Stage 4 — verify and rank signals. The LLM judges relevance/specificity/sensitivity; code owns
grounding, recency, sensitivity overrides and the final score, so the ranking is explainable."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from urllib.parse import urlsplit

from ...llm import render_prompt
from ...models import Signal, SignalJudgements, StageResult
from ..context import RunContext
from .base import Stage

WEIGHTS = {"relevance": 0.35, "specificity": 0.25, "recency": 0.20, "credibility": 0.10, "person_bonus": 0.10}
HALF_LIFE_DAYS = 90
STALE_DAYS = 365
UNKNOWN_DATE_RECENCY = 0.3
CAUTION_PENALTY = 0.6
# The judge rates relevance to what we sell; below this a signal can't carry a message, however fresh.
# (Live: "local chef opens restaurants" scored 0.40 overall on recency alone and was offered as a hook.)
RELEVANCE_FLOOR = 0.3

AVOID_TYPES = {"layoffs", "legal", "security_incident"}
SENSITIVE_KEYWORDS = (
    "layoff", "laid off", "redundanc", "lawsuit", "sued", "breach", "bankrupt", "insolven",
    "passed away", "died", "death", "investigation", "fraud", "restructur", "recall", "resign",
)  # fmt: skip
_SENS_ORDER = {"none": 0, "caution": 1, "avoid": 2}


def canon_url(url: str) -> str:
    p = urlsplit(url.strip())
    return f"{p.netloc.lower().removeprefix('www.')}{p.path.rstrip('/')}"


def recency_score(published: str | None, now: datetime) -> tuple[float, bool, int | None]:
    if not published:
        return UNKNOWN_DATE_RECENCY, False, None
    try:
        d = datetime.fromisoformat(published[:10]).replace(tzinfo=UTC)
    except ValueError:
        return UNKNOWN_DATE_RECENCY, False, None
    age = max((now - d).days, 0)
    return round(0.5 ** (age / HALF_LIFE_DAYS), 3), age > STALE_DAYS, age


def rule_sensitivity(sig: dict) -> str:
    if sig["type"] in AVOID_TYPES:
        return "avoid"
    text = f"{sig['summary']} {sig.get('evidence_quote') or ''}".lower()
    return "caution" if any(k in text for k in SENSITIVE_KEYWORDS) else "none"


class ScoreStage(Stage):
    name = "score"
    label = "Verify & rank signals"
    description = "Drop ungrounded/stale signals, gate sensitive ones, score the rest"

    async def run(self, ctx: RunContext) -> StageResult:
        raw = ctx.state.get("signals", [])
        if not raw:
            ctx.state["scored_signals"] = []
            return StageResult(status="warn", summary="Nothing to score")

        t = ctx.state["target"]
        prompt = render_prompt(
            "score",
            full_name=t["full_name"],
            title=t.get("title") or "unknown",
            company=t["company"],
            seller=ctx.seller.as_prompt_block(),
            signals=json.dumps(
                [
                    {k: s[k] for k in ("id", "type", "level", "summary", "source_url", "published_date")}
                    for s in raw
                ],
                indent=1,
            ),
        )
        judged = await ctx.llm.complete_json("score", prompt, SignalJudgements, ctx, tier="fast")
        by_id = {j.signal_id: j for j in judged.judgements}
        retrieved = {canon_url(s["url"]) for s in ctx.state["sources"]}

        scored: list[Signal] = []
        for s in raw:
            j = by_id.get(s["id"])
            recency, stale, age = recency_score(s.get("published_date"), ctx.now)
            llm_sens = j.sensitivity if j else "none"
            rule_sens = rule_sensitivity(s)
            sens = max(llm_sens, rule_sens, key=_SENS_ORDER.get)
            sig = Signal(
                **s,
                grounded=canon_url(s["source_url"]) in retrieved,
                recency=recency,
                stale=stale,
                relevance=j.relevance if j else 0.0,
                specificity=j.specificity if j else 0.0,
                credibility=j.credibility if j else 0.0,
                sensitivity=sens,
                rationale=j.rationale if j else "No judgement returned",
            )
            score = (
                WEIGHTS["relevance"] * sig.relevance
                + WEIGHTS["specificity"] * sig.specificity
                + WEIGHTS["recency"] * sig.recency
                + WEIGHTS["credibility"] * sig.credibility
                + (WEIGHTS["person_bonus"] if sig.level == "person" else 0)
            )
            if sens == "caution":
                score *= CAUTION_PENALTY
            sig.score = round(score, 3)

            if not sig.grounded:
                sig.eligible, sig.exclusion_reason = False, "Source URL never appeared in search results"
                ctx.flag(
                    "UNGROUNDED_SIGNAL_DROPPED", "info", f"Dropped unverifiable claim: {sig.summary[:80]}"
                )
            elif stale:
                sig.eligible, sig.exclusion_reason = False, f"Stale ({age} days old)"
            elif sens == "avoid":
                sig.eligible, sig.exclusion_reason = False, "Sensitive — never used as an opener"
                ctx.flag(
                    "SENSITIVE_SIGNAL_SUPPRESSED",
                    "warn",
                    f"Recent sensitive news held back from the draft: {sig.summary[:100]}",
                )
            elif sig.relevance < RELEVANCE_FLOOR:
                sig.eligible, sig.exclusion_reason = False, "Not relevant to what we sell"
            scored.append(sig)
            await ctx.log(
                f"{sig.id} score={sig.score:.2f} {'✓' if sig.eligible else '✗ ' + (sig.exclusion_reason or '')}",
                {"signal_id": sig.id},
            )

        scored.sort(key=lambda x: (x.eligible, x.score), reverse=True)
        ctx.state["scored_signals"] = [s.model_dump() for s in scored]
        eligible = [s for s in scored if s.eligible]
        summary = f"{len(eligible)}/{len(scored)} signals usable"
        if eligible:
            summary += f" · top: {eligible[0].summary[:70]} ({eligible[0].score:.2f})"
        return StageResult(
            status="ok" if eligible else "warn",
            summary=summary,
            output={"eligible": len(eligible), "total": len(scored)},
        )
