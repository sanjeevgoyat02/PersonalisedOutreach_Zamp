"""LLM interface used by every stage. Two operations only:

- search_and_extract(): research (news search run by our code, or Claude's server-side web search)
  -> structured result + the URLs that
  were actually retrieved (used downstream as the grounding whitelist).
- complete_json(): plain structured generation (judging, hook selection, drafting, QA).

`task` names a prompt file in llm/prompts/ AND is part of the record/replay cache key.
"""

from __future__ import annotations

from pathlib import Path
from string import Template
from typing import Any, Literal, Protocol, TypeVar

from pydantic import BaseModel

T = TypeVar("T", bound=BaseModel)
Tier = Literal["smart", "fast"]

PROMPTS_DIR = Path(__file__).parent / "prompts"


class SourceRef(BaseModel):
    url: str
    title: str | None = None
    page_age: str | None = None


class LLMContext(Protocol):
    """What an LLM client needs from the running pipeline (implemented by RunContext)."""

    stage: str | None

    async def log(self, message: str, data: Any = None) -> None: ...

    def add_usage(self, model: str, input_tokens: int, output_tokens: int, web_searches: int = 0) -> None: ...


class LLM(Protocol):
    name: str

    async def search_and_extract(
        self,
        task: str,
        prompt: str,
        schema: type[T],
        ctx: LLMContext,
        max_searches: int,
        seed_queries: list[str] | None = None,
    ) -> tuple[T, list[SourceRef]]:
        """`seed_queries` are searches code requires on top of whatever the model plans."""
        ...

    async def complete_json(
        self, task: str, prompt: str, schema: type[T], ctx: LLMContext, tier: Tier = "fast"
    ) -> T: ...


def render_prompt(name: str, **variables: Any) -> str:
    """Prompts are markdown files with $placeholders (string.Template, so JSON braces are safe)."""
    text = (PROMPTS_DIR / f"{name}.md").read_text()
    return Template(text).safe_substitute({k: "" if v is None else str(v) for k, v in variables.items()})
