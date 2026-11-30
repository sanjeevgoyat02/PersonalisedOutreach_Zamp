from .base import Stage
from .draft import DraftStage
from .hook import HookStage
from .intake import IntakeStage
from .qa import QAStage
from .research import ResearchStage
from .resolve import ResolveStage
from .score import ScoreStage

# Order matters. Keep `name`s stable: they are persisted in run state and used by the UI.
STAGES: list[Stage] = [
    IntakeStage(),
    ResolveStage(),
    ResearchStage(),
    ScoreStage(),
    HookStage(),
    DraftStage(),
    QAStage(),
]
STAGE_INDEX = {s.name: i for i, s in enumerate(STAGES)}

__all__ = ["STAGES", "STAGE_INDEX", "Stage"]
