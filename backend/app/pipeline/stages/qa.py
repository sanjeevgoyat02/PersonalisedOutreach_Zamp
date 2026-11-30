"""Stage 7 — check the draft before a human ever sees it. Deterministic checks first (cheap,
explainable), then an LLM judge for genericness / unsupported claims / tone. One automatic
revision on blocking failures; whatever is left is surfaced to the rep, never silently shipped."""

from __future__ import annotations

import json
import re

from ...llm import render_prompt
from ...models import QACheck, QAJudgement, QAReport, StageResult
from ..context import RunContext
from .base import Stage
from .draft import generate_draft

PLACEHOLDER_RE = re.compile(r"\{\{|\}\}|\[(?:first ?name|name|company|title)\]|<[A-Z_]{3,}>", re.IGNORECASE)
SENSITIVE_TERMS = {
    "layoffs": ["layoff", "laid off", "redundan", "job cuts", "restructur"],
    "legal": ["lawsuit", "litigation", "sued", "settlement"],
    "security_incident": ["breach", "hack", "incident", "ransomware"],
}
# A signal can also be marked `avoid` by the LLM judge while having an ordinary type (e.g. `press`:
# "CEO stepped down amid investigation"). Those get checked against the whole sensitive vocabulary.
GENERIC_SENSITIVE_TERMS = sorted(
    {t for terms in SENSITIVE_TERMS.values() for t in terms}
    | {"step down", "stepped down", "stepping down", "resign", "investigation", "bankrupt", "insolven",
       "recall", "fraud", "passed away", "tough time", "difficult time", "challenging time"}
)  # fmt: skip


def leak_terms(signal: dict) -> list[str]:
    return SENSITIVE_TERMS.get(signal["type"], GENERIC_SENSITIVE_TERMS)


def deterministic_checks(ctx: RunContext) -> list[QACheck]:
    d = ctx.state["draft"]
    body, subjects = d["body"], d["subject_lines"]
    signals = ctx.state.get("scored_signals", [])
    eligible_ids = {s["id"] for s in signals if s["eligible"]}
    max_words = ctx.seller.max_words
    checks: list[QACheck] = []

    wc = d["word_count"]
    checks.append(
        QACheck(
            name="length",
            passed=wc <= max_words,
            severity="block" if wc > max_words * 1.3 else "warn",
            detail=f"{wc} words (limit {max_words})",
        )
    )
    ph = PLACEHOLDER_RE.findall(body + " ".join(subjects))
    checks.append(
        QACheck(
            name="no_placeholders", passed=not ph, severity="block", detail=f"Found: {ph}" if ph else "None"
        )
    )

    lowered = body.lower()
    banned = [p for p in ctx.seller.banned_phrases if p.lower() in lowered]
    checks.append(
        QACheck(
            name="banned_phrases", passed=not banned, severity="block", detail=", ".join(banned) or "None"
        )
    )

    unsupported = [c["text"] for c in d.get("claims", []) if c.get("signal_id") not in eligible_ids]
    checks.append(
        QACheck(
            name="claims_grounded",
            passed=not unsupported,
            severity="block",
            detail=f"Unsupported: {unsupported}"
            if unsupported
            else f"{len(d.get('claims', []))} claims, all sourced",
        )
    )

    leaked: list[str] = []
    for s in signals:
        if s["sensitivity"] == "avoid":
            leaked += [term for term in leak_terms(s) if term in lowered and term not in leaked]
    checks.append(
        QACheck(
            name="sensitive_topics_avoided",
            passed=not leaked,
            severity="block",
            detail=f"Mentions: {leaked}" if leaked else "No suppressed topics referenced",
        )
    )

    paragraphs = [b for b in re.split(r"\n\s*\n", body.strip()) if b.strip()]
    checks.append(
        QACheck(
            name="formatting",
            passed=len(paragraphs) >= 3,
            severity="block",
            detail=f"{len(paragraphs)} paragraph(s)"
            + ("" if len(paragraphs) >= 3 else " — needs short paragraphs + sign-off"),
        )
    )

    long_subj = [s for s in subjects if len(s) > 60]
    checks.append(
        QACheck(
            name="subject_lines",
            passed=bool(subjects) and not long_subj,
            severity="warn",
            detail=f"{len(subjects)} options" + (f"; too long: {long_subj}" if long_subj else ""),
        )
    )
    first = ctx.state["target"]["first_name"]
    checks.append(
        QACheck(
            name="addressed_by_name",
            passed=first.lower() in lowered,
            severity="warn",
            detail=f"Uses '{first}'",
        )
    )
    return checks


async def judge(ctx: RunContext) -> list[QACheck]:
    d = ctx.state["draft"]
    prompt = render_prompt(
        "qa",
        draft=json.dumps({"subject_lines": d["subject_lines"], "body": d["body"]}, indent=1),
        signals=json.dumps(
            [
                {k: s[k] for k in ("id", "summary", "source_url")}
                for s in ctx.state.get("scored_signals", [])
                if s["eligible"]
            ],
            indent=1,
        ),
        target=json.dumps(ctx.state["target"]),
        do_not_mention=json.dumps(
            [s["summary"] for s in ctx.state.get("scored_signals", []) if s["sensitivity"] == "avoid"]
        ),
    )
    j = await ctx.llm.complete_json("qa", prompt, QAJudgement, ctx, tier="fast")
    return [
        QACheck(
            name="judge_sensitive_mentions",
            passed=not j.sensitive_mentions,
            severity="block",
            detail="; ".join(j.sensitive_mentions) or "No held-back topics alluded to",
        ),
        QACheck(
            name="not_generic",
            passed=j.genericness <= 2,
            severity="block" if j.genericness >= 4 else "warn",
            detail=f"Genericness {j.genericness}/5" + (f" — {j.suggestion}" if j.suggestion else ""),
        ),
        QACheck(
            name="judge_unsupported_claims",
            passed=not j.unsupported_claims,
            severity="block",
            detail="; ".join(j.unsupported_claims) or "None",
        ),
        QACheck(
            name="tone", passed=not j.tone_issues, severity="warn", detail="; ".join(j.tone_issues) or "OK"
        ),
    ]


class QAStage(Stage):
    name = "qa"
    label = "Quality gate"
    description = "Grounding, length, tone, sensitive-topic and genericness checks (+1 auto-revision)"

    async def run(self, ctx: RunContext) -> StageResult:
        revisions = 0
        while True:
            checks = deterministic_checks(ctx) + await judge(ctx)
            blocking = [c for c in checks if not c.passed and c.severity == "block"]
            # A "personalised but formulaic" draft (genericness 3) isn't blocking, but it's worth the one
            # automatic rewrite using the judge's suggestion; if it's still a 3 afterwards the rep sees a warning.
            to_fix = blocking + [
                c for c in checks if c.name == "not_generic" and not c.passed and c not in blocking
            ]
            for c in checks:
                await ctx.log(f"{'✓' if c.passed else '✗'} {c.name}: {c.detail}")
            if not to_fix or revisions >= ctx.settings.max_qa_revisions:
                break
            revisions += 1
            feedback = "Fix these problems: " + " | ".join(f"{c.name}: {c.detail}" for c in to_fix)
            await ctx.log(f"Revising draft (attempt {revisions}) — {feedback}")
            await generate_draft(ctx, feedback=feedback)

        report = QAReport(passed=not blocking, checks=checks, revisions=revisions)
        ctx.state["qa"] = report.model_dump()
        if blocking:
            ctx.flag(
                "QA_FAILED",
                "block",
                "Draft still fails: " + ", ".join(c.name for c in blocking) + " — edit before sending",
            )
            return StageResult(
                status="warn", summary=f"{len(blocking)} blocking issue(s) remain — rep must fix"
            )
        warns = [c for c in checks if not c.passed]
        return StageResult(
            status="warn" if warns else "ok",
            summary=f"Passed{f' with {len(warns)} warning(s)' if warns else ''}"
            + (f" after {revisions} revision(s)" if revisions else ""),
        )
