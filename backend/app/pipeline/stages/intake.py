"""Stage 1 — normalise the input and apply hard guardrails before spending any money on research."""

from __future__ import annotations

import re

from ...models import StageResult
from ...seller import normalise_company
from ..context import RunContext
from .base import Stage


def normalise_domain(domain: str | None) -> str | None:
    if not domain:
        return None
    d = re.sub(r"^https?://", "", domain.strip().lower())
    return d.split("/")[0].removeprefix("www.") or None


def exclusion_reason(ctx: RunContext, company: str, domain: str | None) -> str | None:
    """Competitors, existing customers and do-not-contact domains are never prospected.
    Re-used by the resolve stage: a job change can move someone INTO an excluded account."""
    norm = normalise_company(company)
    s = ctx.seller
    if any(normalise_company(c) == norm for c in s.competitors):
        return f"{company} is a competitor"
    if any(normalise_company(c) == norm for c in s.existing_customers):
        return f"{company} is an existing customer — route to the account manager, not cold outreach"
    if domain and domain in {d.lower() for d in s.do_not_contact_domains}:
        return f"{domain} is on the do-not-contact list"
    return None


class IntakeStage(Stage):
    name = "intake"
    label = "Intake & guardrails"
    description = "Normalise input, check exclusion lists before any research spend"

    async def run(self, ctx: RunContext) -> StageResult:
        p = ctx.prospect
        full_name = " ".join(p.full_name.split())
        target = {
            "full_name": full_name,
            "first_name": full_name.split(" ")[0],
            "title": (p.title or "").strip() or None,
            "company": " ".join(p.company.split()),
            "company_domain": normalise_domain(p.company_domain),
            "linkedin_url": p.linkedin_url,
        }
        ctx.state["target"] = target
        await ctx.log(
            f"Target: {target['full_name']} · {target['title'] or 'title unknown'} · {target['company']}"
        )

        if reason := exclusion_reason(ctx, target["company"], target["company_domain"]):
            ctx.flag("EXCLUDED_ACCOUNT", "block", reason)
            await ctx.log(f"Stopped: {reason}")
            return StageResult(status="stop", summary=f"Do not contact — {reason}")

        if p.rep_notes:
            await ctx.log("Rep notes attached; will be passed to research + drafting")
        return StageResult(
            status="ok", summary="Input normalised, account not excluded", output={"target": target}
        )
