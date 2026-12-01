"""Stage 2 — make sure we're researching the right human at the right company.

Decisions (deterministic, on top of the model's candidates):
- ambiguous / low-confidence / two close candidates  -> PAUSE (needs_input) and ask the rep
- rep says finance title, best match isn't finance    -> PAUSE (same name, probably a different person)
- role change detected                                -> retarget to the new company, flag it,
                                                         re-check exclusions for the new company;
                                                         moved into a board/advisor seat -> STOP
- new company == the rep's company                    -> not a role change (list is current)
- not found, no website/LinkedIn to anchor it         -> PAUSE (a bare "Atlas" is too ambiguous)
- not found, but website/LinkedIn given               -> proceed on rep-provided details, flag it
"""

from __future__ import annotations

import re

from ...llm import render_prompt
from ...models import Candidate, Resolution, StageResult
from ...seller import same_company
from ..context import RunContext
from .base import Stage
from .intake import exclusion_reason, normalise_domain

# A move into one of these isn't a new buyer, it's someone who left the buying seat.
NON_OPERATING_TITLE_WORDS = ("board", "advisor", "adviser", "investor", "retired", "emeritus", "chair")


def is_future(started: str | None, as_of: str) -> bool:
    """An ISO start date ("2026-12-01" / "2026-12") after the run's date: announced, not started yet."""
    return (
        bool(started and re.fullmatch(r"\d{4}-\d{2}(-\d{2})?", started)) and started > as_of[: len(started)]
    )


def is_non_operating(title: str | None) -> bool:
    return bool(title) and any(w in title.lower() for w in NON_OPERATING_TITLE_WORDS)


# Job-function families. If the rep says the prospect is in finance and the best public match isn't,
# it's probably a different person with the same name (live: "David Kim, CFO, Atlas" matched an attorney
# at a law firm called "...Atlas" with 0.8 model confidence). Unknown families aren't judged.
FINANCE_TITLE_WORDS = (
    "cfo", "chief financial", "finance", "financial", "controller", "comptroller", "accounting",
    "accountant", "payable", "treasurer", "treasury", "fp&a", "chief accounting",
)  # fmt: skip


def is_finance_title(title: str) -> bool:
    return any(w in title.lower() for w in FINANCE_TITLE_WORDS)


def titles_compatible(rep_title: str | None, found_title: str | None) -> bool:
    """Only finance titles (our personas) are judged; anything else, or a missing title, is the rep's call."""
    if not rep_title or not found_title or not is_finance_title(rep_title):
        return True
    return is_finance_title(found_title)


MIN_CONFIDENCE = 0.70
MIN_MARGIN = 0.15


def apply_candidate(ctx: RunContext, c: Candidate) -> None:
    t = ctx.state["target"]
    t.update(
        full_name=c.full_name,
        first_name=c.full_name.split(" ")[0],
        title=c.title or t.get("title"),
        company=c.company,
        company_domain=normalise_domain(c.company_domain) or t.get("company_domain"),
        identity_confidence=c.confidence,
        identity_evidence=c.evidence,
        candidate_id=c.id,
    )


class ResolveStage(Stage):
    name = "resolve"
    label = "Identity resolution"
    description = "Confirm who this is and where they work today"

    async def run(self, ctx: RunContext) -> StageResult:
        # Resumed after the rep picked a candidate (or chose to proceed with their own input).
        if (choice := ctx.state.pop("resolution_choice", None)) is not None:
            if choice == "use_input":
                ctx.flag("IDENTITY_UNVERIFIED", "warn", "Rep chose to proceed with the details they entered")
                return StageResult(status="warn", summary="Proceeding with rep-provided identity")
            cand = Candidate.model_validate(choice)
            apply_candidate(ctx, cand)
            await ctx.log(f"Rep confirmed: {cand.full_name} · {cand.title} · {cand.company}")
            return self._post_checks(
                ctx, Resolution.model_validate(ctx.state.get("resolution", {"status": "resolved"}))
            )

        t = ctx.state["target"]
        prompt = render_prompt(
            "resolve",
            full_name=t["full_name"],
            title=t.get("title") or "unknown",
            company=t["company"],
            company_domain=t.get("company_domain") or "unknown",
            linkedin_url=t.get("linkedin_url") or "not provided",
            rep_notes=ctx.prospect.rep_notes or "none",
            as_of=ctx.now.date().isoformat(),
        )
        res, sources = await ctx.llm.search_and_extract(
            "resolve",
            prompt,
            Resolution,
            ctx,
            ctx.settings.max_searches_resolve,
            seed_queries=[f'"{t["full_name"]}" {t["company"]}', f'"{t["full_name"]}"'],
        )
        ctx.add_sources(sources)
        ctx.state["resolution"] = res.model_dump()
        cands = sorted(res.candidates, key=lambda c: c.confidence, reverse=True)

        if res.status == "not_found" or not cands:
            if not (t.get("company_domain") or t.get("linkedin_url")):
                # Nothing public confirms them AND nothing in the input pins the company down. Researching
                # "Atlas" now would silently pick *some* Atlas and write to the wrong person: ask instead.
                ctx.flag(
                    "IDENTITY_UNVERIFIED",
                    "warn",
                    f"Couldn't find {t['full_name']} at '{t['company']}' publicly, and the company name alone "
                    "is too ambiguous to research. Add the company website or LinkedIn URL, or proceed anyway.",
                )
                await ctx.log(
                    "No public match and no website/LinkedIn to anchor the company; pausing for rep"
                )
                return StageResult(
                    status="needs_input",
                    summary="Couldn't verify identity — waiting for rep",
                    output={"candidates": [], "notes": res.notes},
                )
            ctx.flag(
                "IDENTITY_UNVERIFIED",
                "warn",
                "Could not verify this person publicly; using rep-provided details",
            )
            return StageResult(status="warn", summary="Identity not verified — proceeding on rep input")

        top = cands[0]
        close_second = len(cands) > 1 and (top.confidence - cands[1].confidence) < MIN_MARGIN
        # A detected job change legitimately has a different title (handled in _post_checks), so skip it.
        title_clash = not res.role_change and not titles_compatible(ctx.prospect.title, top.title)
        if res.status == "ambiguous" or top.confidence < MIN_CONFIDENCE or close_second or title_clash:
            msg = f"{len(cands)} plausible matches — rep must confirm"
            if title_clash:
                msg = (
                    f"Best public match is '{top.title}' at {top.company}, not '{ctx.prospect.title}' — "
                    "probably a different person with the same name. Rep must confirm."
                )
            ctx.flag("IDENTITY_AMBIGUOUS", "warn", msg)
            await ctx.log("Multiple plausible matches; pausing for rep confirmation")
            return StageResult(
                status="needs_input",
                summary=f"Ambiguous identity — {len(cands)} candidates, waiting for rep",
                output={"candidates": [c.model_dump() for c in cands], "notes": res.notes},
            )

        apply_candidate(ctx, top)
        await ctx.log(f"Resolved with confidence {top.confidence:.2f}: {top.evidence}")
        return self._post_checks(ctx, res)

    def _post_checks(self, ctx: RunContext, res: Resolution) -> StageResult:
        t = ctx.state["target"]
        status, summary = "ok", f"Resolved: {t['full_name']} · {t.get('title')} · {t['company']}"
        rc = res.role_change
        if rc and same_company(rc.current_company, ctx.prospect.company):
            # The model reported their *last* move, but they already work where the rep's list says:
            # the list is current, so this is background, not a stale-CRM edge case.
            ctx.state["previous_role"] = rc.model_dump()
            if is_future(rc.started, ctx.state["as_of"]):
                summary += f" (joining from {rc.previous_company}; starts {rc.started})"
            else:
                summary += f" (joined from {rc.previous_company}{' in ' + rc.started if rc.started else ''})"
            rc = None
        if rc:
            original = ctx.prospect.company
            t.update(
                company=rc.current_company,
                title=rc.current_title or t.get("title"),
                company_domain=normalise_domain(rc.current_company_domain) or None,
            )
            ctx.state["role_change"] = rc.model_dump()
            if is_future(rc.started, ctx.state["as_of"]):  # announced, not started yet
                move = f"Moving from {rc.previous_company} to {rc.current_company} (starts {rc.started})"
                now = f"joining {rc.current_company} as {t.get('title')} on {rc.started}"
            else:
                move = (
                    f"Moved from {rc.previous_company} to {rc.current_company}"
                    f"{' (' + rc.started + ')' if rc.started else ''}"
                )
                now = f"now {t.get('title')} at {rc.current_company}"
            ctx.flag("ROLE_CHANGE_DETECTED", "warn", f"{move}. Your list says '{original}' — update CRM.")
            status, summary = "warn", f"Role change: {now} — retargeted"
            if is_non_operating(rc.current_title):
                ctx.flag(
                    "NOT_A_BUYER",
                    "block",
                    f"{t['full_name']} is no longer in an operating finance role (now {rc.current_title} at "
                    f"{rc.current_company}). Find who replaced them at {rc.previous_company} instead.",
                )
                return StageResult(
                    status="stop", summary=f"Do not contact — now {rc.current_title}, not a buyer"
                )
            if reason := exclusion_reason(ctx, t["company"], t.get("company_domain")):
                ctx.flag("EXCLUDED_ACCOUNT", "block", reason)
                return StageResult(status="stop", summary=f"Do not contact — {reason}")
        return StageResult(status=status, summary=summary, output={"target": t})
