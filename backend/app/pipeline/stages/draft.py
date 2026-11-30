"""Stage 6 — write the draft. Every factual claim must name the signal that supports it."""

from __future__ import annotations

import json

from ...llm import render_prompt
from ...models import Draft, StageResult
from ..context import RunContext
from .base import Stage


async def generate_draft(ctx: RunContext, feedback: str | None = None) -> Draft:
    t = ctx.state["target"]
    hook = ctx.state["hook_choice"]["primary"]
    signals = ctx.state.get("scored_signals", [])
    supporting = [s for s in signals if s["id"] in hook["signal_ids"]]
    context_signals = [s for s in signals if s["eligible"] and s["id"] not in hook["signal_ids"]][:3]
    do_not_mention = [s["summary"] for s in signals if s["sensitivity"] == "avoid"]
    handle_with_care = [s["summary"] for s in signals if s["eligible"] and s["sensitivity"] == "caution"]

    def slim(items: list[dict]) -> str:
        return json.dumps(
            [{k: s[k] for k in ("id", "summary", "published_date", "source_url")} for s in items], indent=1
        )

    prompt = render_prompt(
        "draft",
        first_name=t["first_name"],
        full_name=t["full_name"],
        title=t.get("title") or "unknown",
        company=t["company"],
        channel=ctx.prospect.channel,
        seller=ctx.seller.as_prompt_block(),
        hook=json.dumps(hook, indent=1),
        supporting_signals=slim(supporting),
        context_signals=slim(context_signals),
        do_not_mention=json.dumps(do_not_mention) if do_not_mention else "none",
        handle_with_care=json.dumps(handle_with_care) if handle_with_care else "none",
        role_change=json.dumps(ctx.state.get("role_change")) if ctx.state.get("role_change") else "none",
        rep_notes=ctx.prospect.rep_notes or "none",
        max_words=ctx.seller.max_words,
        feedback=feedback or ctx.state.get("draft_instruction") or "none",
    )
    draft = await ctx.llm.complete_json("draft", prompt, Draft, ctx, tier="smart")
    # The signature is the seller's, not the model's to forget or reword.
    if ctx.seller.sender_name.lower() not in draft.body.lower():
        draft.body = f"{draft.body.rstrip()}\n\n{ctx.seller.sender_name}\n{ctx.seller.sender_title}"
    ctx.state["draft"] = {**draft.model_dump(), "word_count": len(draft.body.split())}
    return draft


class DraftStage(Stage):
    name = "draft"
    label = "Draft message"
    description = "Write a short, specific message grounded in the chosen hook"

    async def run(self, ctx: RunContext) -> StageResult:
        draft = await generate_draft(ctx)
        await ctx.log(f"Subject options: {' | '.join(draft.subject_lines)}")
        return StageResult(
            status="ok",
            summary=f"{len(draft.body.split())} words · {len(draft.claims)} grounded claims",
            output={"subject": draft.subject_lines[0] if draft.subject_lines else None},
        )
