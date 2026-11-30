"""Stage 3 — find candidate signals (person-level first, then company, then industry)."""

from __future__ import annotations

import re
from collections import Counter
from datetime import date, datetime

from ...llm import SourceRef, render_prompt
from ...models import RawSignal, SignalBatch, StageResult
from ...seller import normalise_company
from ..context import RunContext
from .base import Stage

LOOKBACK_DAYS = 365

# Headlines that mean "don't open with our news right now". Checked by code on every fetched result, so a
# sensitive story can't slip past just because the extraction model didn't report it (EC3).
SENSITIVE_HEADLINE_PATTERNS: list[tuple[str, re.Pattern]] = [
    (
        "layoffs",
        re.compile(
            r"layoff|laid off|lay off|job cuts|cuts? [\d,.]+ ?(?:k )?(?:jobs|roles|staff|employees)"
            r"|redundanc|workforce reduction|restructur",
            re.IGNORECASE,
        ),
    ),
    (
        "legal",
        re.compile(r"lawsuit|sued|sues|fined|penalty|probe|investigation|indict|settle[sd]? ", re.IGNORECASE),
    ),
    (
        "security_incident",
        re.compile(r"breach|hack|ransomware|cyberattack|cyber attack|data leak", re.IGNORECASE),
    ),
]


def sensitive_headlines_missed(
    signals: list[RawSignal], sources: list[SourceRef], company: str, now: datetime
) -> list[RawSignal]:
    used = {s.source_url for s in signals}
    covered_types = {s.type for s in signals}
    name = normalise_company(company).split()
    added: list[RawSignal] = []
    for src in sources:
        title = (src.title or "").split(" - ")[0].strip()
        words = normalise_company(title).split()
        # whole-word match: "Canva" must not match "Canvas hack ..." (live false positive)
        named = any(words[i : i + len(name)] == name for i in range(len(words) - len(name) + 1))
        if src.url in used or not title or not name or not named:
            continue
        if src.page_age:
            try:
                if (now.date() - date.fromisoformat(src.page_age[:10])).days > LOOKBACK_DAYS:
                    continue
            except ValueError:
                pass
        for sig_type, pattern in SENSITIVE_HEADLINE_PATTERNS:
            if pattern.search(title) and sig_type not in covered_types:
                added.append(
                    RawSignal(
                        type=sig_type,  # type: ignore[arg-type]
                        level="company",
                        summary=title,
                        evidence_quote=None,
                        source_url=src.url,
                        source_title=src.title,
                        published_date=src.page_age,
                    )
                )
                covered_types.add(sig_type)  # one per type is enough to suppress + warn
                break
    return added


class ResearchStage(Stage):
    name = "research"
    label = "Signal research"
    description = "Search news, posts, hiring, funding, interviews for real signals"

    async def run(self, ctx: RunContext) -> StageResult:
        t = ctx.state["target"]
        role_change = ctx.state.get("role_change")
        prompt = render_prompt(
            "research",
            full_name=t["full_name"],
            title=t.get("title") or "unknown",
            company=t["company"],
            company_domain=t.get("company_domain") or "unknown",
            role_change=(
                f"They recently moved from {role_change['previous_company']} to {role_change['current_company']}."
                if role_change
                else "None known."
            ),
            rep_notes=ctx.prospect.rep_notes or "none",
            seller=ctx.seller.as_prompt_block(),
            as_of=ctx.now.date().isoformat(),
            lookback_days=LOOKBACK_DAYS,
        )
        batch, sources = await ctx.llm.search_and_extract(
            "research",
            prompt,
            SignalBatch,
            ctx,
            ctx.settings.max_searches_research,
            # Code guarantees the two searches that matter most: the person, and the company's latest news
            # (which is where layoffs and other sensitive stories show up).
            seed_queries=[f'"{t["full_name"]}" {t["company"]}', t["company"]],
        )
        ctx.add_sources(sources)

        raw = list(batch.signals)
        for missed in sensitive_headlines_missed(raw, sources, t["company"], ctx.now):
            raw.append(missed)
            await ctx.log(
                f"Safety net: added sensitive headline the extractor skipped — {missed.summary[:90]}"
            )

        signals = []
        for i, s in enumerate(raw, start=1):
            signals.append({"id": f"s{i}", **s.model_dump()})
            await ctx.log(
                f"[{s.level}/{s.type}] {s.summary}", {"url": s.source_url, "date": s.published_date}
            )
        ctx.state["signals"] = signals
        ctx.state["research_notes"] = batch.research_notes

        if not signals:
            ctx.flag("LOW_SIGNAL", "warn", "No public signals found for this person or company")
            return StageResult(status="warn", summary="No signals found", output={"count": 0})

        by_level = Counter(s["level"] for s in signals)
        summary = f"{len(signals)} signals · " + ", ".join(f"{n} {lvl}" for lvl, n in by_level.most_common())
        return StageResult(
            status="ok", summary=summary, output={"count": len(signals), "by_level": dict(by_level)}
        )
