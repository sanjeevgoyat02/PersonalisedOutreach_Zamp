"""Test double for the LLM. Tests only — the app always runs live.

Each file in tests/fixtures/scenarios/ holds, per task, exactly what a real model would return for that
prospect. That makes the pipeline's own logic (gating, grounding, scoring, pausing, QA) testable offline,
deterministically, with no API key or spend. Variant keys let human-in-the-loop branches get their own
responses: `task@<candidate_id>`, `task@instruction`, `task@hook:<s1+s2>`, then plain `task`.
"""

from __future__ import annotations

import json
from pathlib import Path

from app.llm.base import LLMContext, SourceRef, T, Tier
from app.seller import normalise_company

FIXTURES_DIR = Path(__file__).parent / "fixtures" / "scenarios"
AS_OF = "2026-11-25"  # every scenario is written as of this date
ACTIVE_DIR = FIXTURES_DIR  # tests that derive variant scenarios point this at a writable copy


class MissingFixture(RuntimeError):
    pass


def load_scenarios(fixtures_dir: Path | None = None) -> list[dict]:
    return [json.loads(p.read_text()) for p in sorted((fixtures_dir or ACTIVE_DIR).glob("*.json"))]


def _key(full_name: str, company: str) -> tuple[str, str]:
    return (" ".join(full_name.lower().split()), normalise_company(company))


class FakeLLM:
    name = "fake"

    @staticmethod
    def variant_keys(task: str, state: dict) -> list[str]:
        keys = []
        if cid := (state.get("target") or {}).get("candidate_id"):
            keys.append(f"{task}@{cid}")
        if task in ("draft", "qa"):
            if state.get("draft_instruction"):
                keys.append(f"{task}@instruction")
            if ids := ((state.get("hook_choice") or {}).get("primary") or {}).get("signal_ids"):
                keys.append(f"{task}@hook:{'+'.join(ids)}")
        return [*keys, task]

    def _response(self, task: str, ctx: LLMContext) -> dict:
        p = ctx.prospect  # type: ignore[attr-defined]
        want = _key(p.full_name, p.company)
        scenario = next((s for s in load_scenarios() if _key(**_name_co(s["prospect"])) == want), None)
        if not scenario:
            raise MissingFixture(f"No test scenario for {p.full_name} / {p.company}")
        responses = scenario["responses"]
        for key in self.variant_keys(task, ctx.state):  # type: ignore[attr-defined]
            if key in responses:
                return responses[key]
        raise MissingFixture(f"Scenario '{scenario['id']}' has no response for task '{task}'")

    async def search_and_extract(
        self,
        task: str,
        prompt: str,
        schema: type[T],
        ctx: LLMContext,
        max_searches: int,
        seed_queries: list[str] | None = None,
    ) -> tuple[T, list[SourceRef]]:
        data = self._response(task, ctx)
        for query in [*(seed_queries or []), *data.get("_queries", [])]:
            await ctx.log(f"Searching: {query}")
        sources = [SourceRef(**s) for s in data.get("_sources", [])]
        ctx.add_usage("fake", 0, 0, web_searches=len(data.get("_queries", [])))
        return schema.model_validate({k: v for k, v in data.items() if not k.startswith("_")}), sources

    async def complete_json(
        self, task: str, prompt: str, schema: type[T], ctx: LLMContext, tier: Tier = "fast"
    ) -> T:
        data = self._response(task, ctx)
        ctx.add_usage("fake", 0, 0)
        return schema.model_validate({k: v for k, v in data.items() if not k.startswith("_")})


def _name_co(prospect: dict) -> dict:
    return {"full_name": prospect["full_name"], "company": prospect["company"]}
