"""Real Claude client.

search_and_extract is two calls on purpose:
  1) research call (smart model + server-side web search) -> free-text notes; we capture every URL
     the search tool actually returned and stream each search query to the live run view;
  2) extraction call (fast model + structured output) -> typed result.
The URL set from (1) is the grounding whitelist: a signal whose source_url was never retrieved is
treated as hallucinated and dropped in the scoring stage.
"""

from __future__ import annotations

import copy
import json
import re
from typing import Any

import anthropic
from anthropic import AsyncAnthropic
from pydantic import ValidationError

from ..config import Settings
from .base import LLMContext, SourceRef, T, Tier, render_prompt

RESEARCH_SYSTEM = (
    "You are a meticulous B2B sales researcher. You only report facts you found in search results, "
    "always with the exact source URL and publication date when available. Never guess or embellish. "
    "If you can't find something, say so plainly."
)
JSON_SYSTEM = "You return only valid JSON matching the provided schema. No prose, no markdown fences."

# Sonnet 5.5 / Haiku 5.5 think adaptively by default, and thinking tokens count against max_tokens.
# 4-6k was enough for the JSON itself but risked truncating it mid-object once thinking is included.
RESEARCH_MAX_TOKENS = 16000
JSON_MAX_TOKENS = 16000


class ModelStopped(RuntimeError):
    """The model ended for a reason that leaves no usable answer (refusal / truncated output)."""


def _check_stop(resp: Any, task: str) -> None:
    if resp.stop_reason == "refusal":
        details = getattr(resp, "stop_details", None)
        category = getattr(details, "category", None) if details else None
        raise ModelStopped(
            f"[{task}] model declined the request (refusal{': ' + category if category else ''})"
        )
    if resp.stop_reason == "max_tokens":
        raise ModelStopped(f"[{task}] model output hit max_tokens and was truncated")


_UNSUPPORTED_SCHEMA_KEYS = {"title", "default", "minimum", "maximum", "minLength", "maxLength", "examples"}


def to_strict_schema(schema: dict) -> dict:
    """Make a pydantic JSON schema friendlier for structured outputs: closed objects, no
    validation-only keywords (pydantic re-validates the result anyway)."""
    schema = copy.deepcopy(schema)

    def walk(node: Any) -> None:
        if isinstance(node, dict):
            for key in list(node):
                if key in _UNSUPPORTED_SCHEMA_KEYS and not isinstance(node[key], dict | list):
                    node.pop(key)
            if node.get("type") == "object":
                node["additionalProperties"] = False
            for v in node.values():
                walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)

    walk(schema)
    return schema


def _extract_json(text: str) -> str:
    fenced = re.search(r"```(?:json)?\s*(.*?)```", text, re.DOTALL)
    if fenced:
        return fenced.group(1)
    start, end = text.find("{"), text.rfind("}")
    return text[start : end + 1] if start != -1 else text


class AnthropicLLM:
    name = "anthropic"

    def __init__(self, settings: Settings):
        if not settings.anthropic_api_key:
            raise RuntimeError("LLM_PROVIDER=anthropic requires ANTHROPIC_API_KEY")
        self.s = settings
        self.client = AsyncAnthropic(api_key=settings.anthropic_api_key, max_retries=3)

    def _model(self, tier: Tier) -> str:
        return self.s.model_smart if tier == "smart" else self.s.model_fast

    # ------------------------------------------------------------------ research
    async def search_and_extract(
        self,
        task: str,
        prompt: str,
        schema: type[T],
        ctx: LLMContext,
        max_searches: int,
        seed_queries: list[str] | None = None,
    ) -> tuple[T, list[SourceRef]]:
        if seed_queries:
            prompt += "\n\nAlways run these searches too: " + "; ".join(seed_queries)
        model = self._model("smart")
        tools = [{"type": self.s.web_search_tool_type, "name": "web_search", "max_uses": max_searches}]
        messages: list[dict] = [{"role": "user", "content": prompt}]
        sources: dict[str, SourceRef] = {}
        notes: list[str] = []

        for _ in range(5):  # loop only to continue after pause_turn
            resp = await self.client.messages.create(
                model=model,
                max_tokens=RESEARCH_MAX_TOKENS,
                system=RESEARCH_SYSTEM,
                messages=messages,
                tools=tools,
            )
            if resp.stop_reason == "refusal":
                _check_stop(resp, task)
            searches = getattr(getattr(resp.usage, "server_tool_use", None), "web_search_requests", 0) or 0
            ctx.add_usage(model, resp.usage.input_tokens, resp.usage.output_tokens, web_searches=searches)

            for block in resp.content:
                if block.type == "server_tool_use" and block.name == "web_search":
                    query = (block.input or {}).get("query") if isinstance(block.input, dict) else None
                    await ctx.log(f"Searching: {query}" if query else "Searching the web…")
                elif block.type == "web_search_tool_result":
                    if isinstance(block.content, list):
                        for r in block.content:
                            sources[r.url] = SourceRef(url=r.url, title=r.title, page_age=r.page_age)
                        await ctx.log(
                            f"{len(block.content)} results", {"urls": [r.url for r in block.content]}
                        )
                    else:
                        await ctx.log(f"Search error: {getattr(block.content, 'error_code', 'unknown')}")
                elif block.type == "text":
                    cites = [f"[{c.url}]" for c in (block.citations or []) if getattr(c, "url", None)]
                    notes.append(block.text + (" " + " ".join(cites) if cites else ""))

            if resp.stop_reason == "pause_turn":
                messages = [messages[0], {"role": "assistant", "content": resp.content}]
                continue
            break

        await ctx.log(f"Research done — {len(sources)} unique sources. Extracting structure…")
        extract_prompt = render_prompt(
            f"{task}_extract",
            notes="\n".join(notes),
            sources=json.dumps([s.model_dump() for s in sources.values()], indent=1),
        )
        result = await self.complete_json(f"{task}_extract", extract_prompt, schema, ctx, tier="fast")
        return result, list(sources.values())

    # ------------------------------------------------------------- structured
    async def complete_json(
        self, task: str, prompt: str, schema: type[T], ctx: LLMContext, tier: Tier = "fast"
    ) -> T:
        model = self._model(tier)
        json_schema = to_strict_schema(schema.model_json_schema())
        try:
            resp = await self.client.messages.create(
                model=model,
                max_tokens=JSON_MAX_TOKENS,
                system=JSON_SYSTEM,
                messages=[{"role": "user", "content": prompt}],
                output_config={"format": {"type": "json_schema", "schema": json_schema}},
            )
        except anthropic.BadRequestError as e:
            # Schema not accepted by structured outputs -> fall back to instruction-following JSON.
            await ctx.log(f"Structured output rejected ({e.message[:80]}); falling back to prompt JSON")
            resp = await self.client.messages.create(
                model=model,
                max_tokens=JSON_MAX_TOKENS,
                system=JSON_SYSTEM,
                messages=[
                    {
                        "role": "user",
                        "content": f"{prompt}\n\nReturn JSON matching this schema:\n{json.dumps(json_schema)}",
                    }
                ],
            )
        ctx.add_usage(model, resp.usage.input_tokens, resp.usage.output_tokens)
        _check_stop(resp, task)
        text = "".join(b.text for b in resp.content if b.type == "text")
        try:
            return schema.model_validate_json(_extract_json(text))
        except ValidationError:
            # One repair attempt; anything beyond that should surface as a stage failure.
            await ctx.log(f"[{task}] invalid JSON from model, retrying once")
            resp = await self.client.messages.create(
                model=model,
                max_tokens=JSON_MAX_TOKENS,
                system=JSON_SYSTEM,
                messages=[
                    {"role": "user", "content": prompt},
                    {"role": "assistant", "content": text},
                    {
                        "role": "user",
                        "content": "That was not valid against the schema. Return corrected JSON only.",
                    },
                ],
            )
            ctx.add_usage(model, resp.usage.input_tokens, resp.usage.output_tokens)
            _check_stop(resp, task)
            text = "".join(b.text for b in resp.content if b.type == "text")
            return schema.model_validate_json(_extract_json(text))
