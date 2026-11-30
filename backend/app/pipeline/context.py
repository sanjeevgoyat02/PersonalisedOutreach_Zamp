"""RunContext: everything a stage can touch. Stages never talk to the DB/bus directly."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from ..config import Settings
from ..db import DB
from ..events import EventBus
from ..llm import LLM, SourceRef
from ..models import Flag, ProspectInput
from ..seller import SellerProfile

# $/MTok (input, output) for the cost column on the dashboard. Display-only; from the published price
# list (verified 2026-11). Unknown models fall back to the most expensive tier so cost is never understated.
PRICING = {
    "claude-sonnet-5-5": (2.0, 10.0),
    "claude-haiku-5-5": (0.10, 0.50),
    "claude-opus-5-5": (4.0, 20.0),
    "default": (4.0, 20.0),
}
FREE_MODELS_PREFIXES = (
    "gemini-",
    "gemma-",
    "news-search",
    "fake",
)  # Gemini free tier + keyless news feeds: $0
WEB_SEARCH_COST = 0.01


class RunContext:
    def __init__(
        self,
        *,
        run_id: str,
        prospect: ProspectInput,
        state: dict,
        seller: SellerProfile,
        llm: LLM,
        settings: Settings,
        db: DB,
        bus: EventBus,
    ):
        self.run_id = run_id
        self.prospect = prospect
        self.state = state
        self.seller = seller
        self.llm = llm
        self.settings = settings
        self.db = db
        self.bus = bus
        self.stage: str | None = None
        self.state.setdefault("flags", [])
        self.state.setdefault("stages", {})
        self.state.setdefault("sources", [])
        self.state.setdefault(
            "usage", {"input_tokens": 0, "output_tokens": 0, "web_searches": 0, "cost_usd": 0.0}
        )

        # Every run has a fixed "as of" date, stored in its state: AS_OF env pins it for record/replay
        # (prompts embed the date and recency feeds later prompts, so an unpinned date makes every cassette
        # a cache miss the next day); otherwise it's the day the run started. Resumes keep the same date.
        self.state.setdefault("as_of", settings.as_of or datetime.now(UTC).date().isoformat())

    @property
    def now(self) -> datetime:
        return datetime.fromisoformat(self.state["as_of"]).replace(tzinfo=UTC)

    # ------------------------------------------------------------------ events
    async def emit(
        self, type_: str, message: str | None = None, data: Any = None, stage: str | None = "__current__"
    ):
        stage = self.stage if stage == "__current__" else stage
        event = self.db.append_event(self.run_id, type_, stage, message, data)
        self.bus.publish(self.run_id, event)
        return event

    async def log(self, message: str, data: Any = None) -> None:
        await self.emit("stage_log", message, data)

    # ------------------------------------------------------------------ state helpers
    def flag(self, code: str, severity: str, message: str) -> None:
        if any(f["code"] == code and f["message"] == message for f in self.state["flags"]):
            return
        self.state["flags"].append(
            Flag(code=code, severity=severity, message=message, stage=self.stage).model_dump()
        )

    def add_sources(self, sources: list[SourceRef]) -> None:
        known = {s["url"] for s in self.state["sources"]}
        for s in sources:
            if s.url not in known:
                self.state["sources"].append(s.model_dump())
                known.add(s.url)

    def add_usage(self, model: str, input_tokens: int, output_tokens: int, web_searches: int = 0) -> None:
        u = self.state["usage"]
        u["input_tokens"] += input_tokens
        u["output_tokens"] += output_tokens
        u["web_searches"] += web_searches
        if not model.startswith(FREE_MODELS_PREFIXES):
            pin, pout = PRICING.get(model, PRICING["default"])
            u["cost_usd"] = round(
                u["cost_usd"]
                + input_tokens / 1e6 * pin
                + output_tokens / 1e6 * pout
                + web_searches * WEB_SEARCH_COST,
                4,
            )

    def save(self) -> None:
        self.db.update_run(self.run_id, state=self.state)
