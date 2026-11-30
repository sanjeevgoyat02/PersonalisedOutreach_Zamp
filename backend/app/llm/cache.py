"""Record/replay cache around any LLM client.

Why: live web research is slow, costs money and is non-deterministic. For the demo you want to
(1) run the real thing once, (2) replay it byte-identical on stage if the network or API flakes.
LLM_CACHE=auto  -> read cache if present, else call + write
LLM_CACHE=replay -> cache only; a miss is an error (rehearsed-demo mode)
LLM_CACHE=off   -> always call
"""

from __future__ import annotations

import asyncio
import hashlib
import json
from pathlib import Path
from typing import Any

from .base import LLM, LLMContext, SourceRef, T, Tier


class CacheMiss(RuntimeError):
    pass


class _LogRecorder:
    """Passes everything through to the real context, and keeps a copy of each live-view log line so a
    replay can show the same progress (search queries, result counts, retries) instead of a blank stage."""

    def __init__(self, ctx: LLMContext):
        self._ctx = ctx
        self.lines: list[list[Any]] = []

    def __getattr__(self, name: str) -> Any:
        return getattr(self._ctx, name)

    async def log(self, message: str, data: Any = None) -> None:
        self.lines.append([message, data])
        await self._ctx.log(message, data)


class CachedLLM:
    def __init__(self, inner: LLM, cache_dir: Path, mode: str, replay_delay_ms: int = 0):
        self.inner, self.dir, self.mode = inner, cache_dir, mode
        self.delay_s = replay_delay_ms / 1000
        self.name = f"{inner.name}+cache"
        self.dir.mkdir(parents=True, exist_ok=True)

    def _path(self, task: str, prompt: str, schema: type) -> Path:
        key = hashlib.sha256(f"{task}|{schema.__name__}|{prompt}".encode()).hexdigest()[:24]
        return self.dir / f"{task}-{key}.json"

    def _read(self, path: Path) -> dict | None:
        if self.mode in ("auto", "replay") and path.exists():
            return json.loads(path.read_text())
        if self.mode == "replay":
            raise CacheMiss(f"LLM_CACHE=replay but no cache entry {path.name}")
        return None

    async def search_and_extract(
        self,
        task: str,
        prompt: str,
        schema: type[T],
        ctx: LLMContext,
        max_searches: int,
        seed_queries: list[str] | None = None,
    ) -> tuple[T, list[SourceRef]]:
        path = self._path(task, prompt + "\n".join(seed_queries or []), schema)
        if (hit := self._read(path)) is not None:
            await ctx.log(f"(replaying recorded research for '{task}')")
            for message, data in hit.get("logs", []):
                await asyncio.sleep(self.delay_s)
                await ctx.log(message, data)
            return schema.model_validate(hit["result"]), [SourceRef(**s) for s in hit["sources"]]
        rec = _LogRecorder(ctx)
        result, sources = await self.inner.search_and_extract(
            task,
            prompt,
            schema,
            rec,  # type: ignore[arg-type]
            max_searches,
            seed_queries,
        )
        if self.mode != "off":
            path.write_text(
                json.dumps(
                    {
                        "result": result.model_dump(),
                        "sources": [s.model_dump() for s in sources],
                        "logs": rec.lines,
                    },
                    indent=1,
                )
            )
        return result, sources

    async def complete_json(
        self, task: str, prompt: str, schema: type[T], ctx: LLMContext, tier: Tier = "fast"
    ) -> T:
        path = self._path(task, prompt, schema)
        if (hit := self._read(path)) is not None:
            await asyncio.sleep(self.delay_s * 2)  # a stage that "thinks" for a moment reads as real
            return schema.model_validate(hit["result"])
        result = await self.inner.complete_json(task, prompt, schema, ctx, tier)
        if self.mode != "off":
            path.write_text(json.dumps({"result": result.model_dump()}, indent=1))
        return result
