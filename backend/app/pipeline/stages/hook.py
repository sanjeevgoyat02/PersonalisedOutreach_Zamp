"""Stage 5 — pick the single most relevant thread to pull, and say why.

Fallback ladder: person-level signal > company-level signal > role-based angle (flagged LOW_SIGNAL).
Bad-timing rule: if there is NO usable signal and the company had sensitive news in the last 30
days, recommend not sending now instead of writing something tone-deaf.
"""

from __future__ import annotations

import json

from ...llm import render_prompt
from ...models import HookChoice, StageResult
from ..context import RunContext
from .base import Stage
from .score import recency_score

STRONG_SIGNAL = 0.45
MAX_SIGNALS_TO_MODEL = 6
BAD_TIMING_DAYS = 30


class HookStage(Stage):
    name = "hook"
    label = "Hook selection"
    description = "Choose the strongest, safest angle and explain why it matters to this person"

    async def run(self, ctx: RunContext) -> StageResult:
        signals = ctx.state.get("scored_signals", [])
        eligible = [s for s in signals if s["eligible"]]
        suppressed = [s for s in signals if s["sensitivity"] == "avoid"]

        # Regenerate path: the rep picked one of the alternatives in the UI.
        if (idx := ctx.state.pop("forced_hook_index", None)) is not None:
            choice = HookChoice.model_validate(ctx.state["hook_choice"])
            picked = choice.alternatives.pop(idx)
            choice.alternatives.insert(0, choice.primary)
            choice.primary = picked
            ctx.state["hook_choice"] = choice.model_dump()
            return StageResult(status="ok", summary=f"Rep selected alternative hook: {picked.angle}")

        if not eligible:
            recent_bad = [
                s for s in suppressed
                if (age := recency_score(s.get("published_date"), ctx.now)[2]) is not None and age <= BAD_TIMING_DAYS
            ]  # fmt: skip
            if recent_bad:
                ctx.flag(
                    "BAD_TIMING", "block", f"Only recent news is sensitive: {recent_bad[0]['summary'][:100]}"
                )
                return StageResult(
                    status="stop",
                    summary="Recommend holding off — company is in a sensitive moment; revisit in 30–60 days",
                )

        strong = [s for s in eligible if s["score"] >= STRONG_SIGNAL]
        mode = "signal" if strong else "role_fallback"
        if mode == "role_fallback":
            ctx.flag(
                "LOW_SIGNAL",
                "warn",
                "No strong signal — draft uses a role/company-level angle; add your own context",
            )

        t = ctx.state["target"]
        prompt = render_prompt(
            "hook",
            full_name=t["full_name"],
            title=t.get("title") or "unknown",
            company=t["company"],
            seller=ctx.seller.as_prompt_block(),
            mode=mode,
            signals=json.dumps(
                [
                    {
                        k: s[k]
                        for k in ("id", "type", "level", "summary", "published_date", "score", "sensitivity")
                    }
                    for s in eligible[:MAX_SIGNALS_TO_MODEL]
                ],
                indent=1,
            ),
            role_change=json.dumps(ctx.state.get("role_change")) if ctx.state.get("role_change") else "none",
            rep_notes=ctx.prospect.rep_notes or "none",
        )
        choice = await ctx.llm.complete_json("hook", prompt, HookChoice, ctx, tier="smart")

        # Code-side validation: a hook may only cite eligible signals.
        valid_ids = {s["id"] for s in eligible}
        for h in [choice.primary, *choice.alternatives]:
            bad = [i for i in h.signal_ids if i not in valid_ids]
            if bad:
                h.signal_ids = [i for i in h.signal_ids if i in valid_ids]
                await ctx.log(f"Removed ineligible signal refs {bad} from hook '{h.angle[:40]}'")
            if not h.signal_ids:
                h.personalisation_level = "role"
        # Confidence is ours, not the model's: mean score of the signals the hook stands on.
        used = [s["score"] for s in eligible if s["id"] in choice.primary.signal_ids]
        choice.primary.confidence = round(sum(used) / len(used), 2) if used else 0.25

        ctx.state["hook_choice"] = choice.model_dump()
        p = choice.primary
        await ctx.log(f"Hook ({p.personalisation_level}): {p.angle}", {"why": p.why_it_matters})
        return StageResult(
            status="ok" if mode == "signal" else "warn",
            summary=f"[{p.personalisation_level}] {p.angle}",
            output={"confidence": p.confidence, "alternatives": len(choice.alternatives)},
        )
