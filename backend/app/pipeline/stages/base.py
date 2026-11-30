from __future__ import annotations

from abc import ABC, abstractmethod

from ...models import StageResult
from ..context import RunContext


class Stage(ABC):
    name: str  # machine name, stable (used in events, state, UI)
    label: str  # human label for the live run view
    description: str  # one line shown under the label in the UI

    @abstractmethod
    async def run(self, ctx: RunContext) -> StageResult: ...

    def meta(self) -> dict:
        return {"name": self.name, "label": self.label, "description": self.description}
