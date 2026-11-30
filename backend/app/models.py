"""Domain models. These are the contracts between stages, the API, and the UI.

Rule of thumb: the LLM *proposes* (fills the "LLM-facing" models), deterministic code *decides*
(scores, thresholds, gating, flags). Keep LLM-facing schemas small and flat — they are sent to the
API as JSON schemas for structured output.
"""

from __future__ import annotations

from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field

# --------------------------------------------------------------------------------------------------
# Input
# --------------------------------------------------------------------------------------------------


class ProspectInput(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    company: str = Field(min_length=1, max_length=160)
    title: str | None = None
    company_domain: str | None = None
    linkedin_url: str | None = None
    rep_notes: str | None = Field(default=None, max_length=2000)
    channel: Literal["email", "linkedin"] = "email"


# --------------------------------------------------------------------------------------------------
# Run lifecycle
# --------------------------------------------------------------------------------------------------


class RunStatus(str, Enum):
    queued = "queued"
    running = "running"
    needs_input = "needs_input"  # paused, waiting on rep (e.g. identity disambiguation)
    awaiting_review = "awaiting_review"  # draft ready, human must approve/edit/reject
    do_not_send = "do_not_send"  # process recommends no outreach (excluded account, no safe hook, ...)
    approved = "approved"
    rejected = "rejected"
    failed = "failed"


class Flag(BaseModel):
    code: str  # e.g. IDENTITY_AMBIGUOUS, ROLE_CHANGE_DETECTED, SENSITIVE_SIGNAL_SUPPRESSED
    severity: Literal["info", "warn", "block"]
    message: str
    stage: str | None = None


class StageResult(BaseModel):
    status: Literal["ok", "warn", "needs_input", "stop"]
    summary: str
    output: dict | None = None


# --------------------------------------------------------------------------------------------------
# Stage 2 — identity resolution (LLM-facing)
# --------------------------------------------------------------------------------------------------


class Candidate(BaseModel):
    id: str
    full_name: str
    title: str | None = None
    company: str
    company_domain: str | None = None
    location: str | None = None
    evidence: str  # one line: why we think this is (or might be) the person
    source_url: str | None = None
    confidence: float = Field(ge=0, le=1)


class RoleChange(BaseModel):
    previous_company: str
    current_company: str
    current_title: str | None = None
    current_company_domain: str | None = None
    started: str | None = None  # ISO date or "2026-09"
    evidence_url: str | None = None


class Resolution(BaseModel):
    status: Literal["resolved", "ambiguous", "not_found"]
    candidates: list[Candidate] = []
    role_change: RoleChange | None = None
    notes: str | None = None


# --------------------------------------------------------------------------------------------------
# Stage 3/4 — signals
# --------------------------------------------------------------------------------------------------

SignalType = Literal[
    "funding",
    "hiring",
    "product_launch",
    "exec_content",  # interview, podcast, talk, article by the exec
    "person_post",  # LinkedIn / social post by the prospect
    "leadership_change",
    "role_change",
    "partnership",
    "expansion",
    "earnings",
    "press",
    "layoffs",
    "legal",
    "security_incident",
    "other",
]


class RawSignal(BaseModel):
    """What the research step extracts. LLM-facing."""

    type: SignalType
    level: Literal["person", "company", "industry"]
    summary: str  # one factual sentence, no spin
    evidence_quote: str | None = None  # short supporting snippet (<25 words)
    source_url: str
    source_title: str | None = None
    published_date: str | None = None  # ISO yyyy-mm-dd if known


class SignalBatch(BaseModel):
    signals: list[RawSignal]
    research_notes: str | None = None


class SignalJudgement(BaseModel):
    """LLM judge output for one signal. LLM-facing."""

    signal_id: str
    relevance: float = Field(ge=0, le=1)  # to the seller's offer + this persona
    specificity: float = Field(ge=0, le=1)  # concrete & unique vs generic
    credibility: float = Field(ge=0, le=1)  # source quality
    sensitivity: Literal["none", "caution", "avoid"]
    rationale: str


class SignalJudgements(BaseModel):
    judgements: list[SignalJudgement]


class Signal(RawSignal):
    """A signal after deterministic scoring. Not LLM-facing."""

    id: str
    grounded: bool = True  # source_url was actually returned by a search
    recency: float = 0.0
    relevance: float = 0.0
    specificity: float = 0.0
    credibility: float = 0.0
    sensitivity: Literal["none", "caution", "avoid"] = "none"
    stale: bool = False
    score: float = 0.0
    eligible: bool = True
    rationale: str | None = None
    exclusion_reason: str | None = None


# --------------------------------------------------------------------------------------------------
# Stage 5 — hook (LLM-facing)
# --------------------------------------------------------------------------------------------------


class Hook(BaseModel):
    signal_ids: list[str]
    angle: str  # the thread we pull, in one line
    why_it_matters: str  # why this matters to THIS person in THIS role
    bridge_to_offer: str  # how it connects to what we sell, without a pitch-slap
    personalisation_level: Literal["person", "company", "role"]
    confidence: float = Field(ge=0, le=1)


class HookChoice(BaseModel):
    primary: Hook
    alternatives: list[Hook] = []


# --------------------------------------------------------------------------------------------------
# Stage 6 — draft (LLM-facing)
# --------------------------------------------------------------------------------------------------


class Claim(BaseModel):
    text: str  # a factual statement made in the draft about the prospect/company
    signal_id: str | None  # which signal supports it (None = unsupported -> QA fails)


class Draft(BaseModel):
    subject_lines: list[str]
    body: str
    claims: list[Claim] = []
    rep_notes: str | None = None  # anything the rep should know before sending


# --------------------------------------------------------------------------------------------------
# Stage 7 — QA
# --------------------------------------------------------------------------------------------------


class QAJudgement(BaseModel):
    """LLM judge output. LLM-facing."""

    genericness: int = Field(ge=1, le=5)  # 1 = clearly written for this person, 5 = template
    unsupported_claims: list[str] = []
    sensitive_mentions: list[str] = []  # phrases that mention/allude to a do-not-mention topic
    tone_issues: list[str] = []
    suggestion: str | None = None


class QACheck(BaseModel):
    name: str
    passed: bool
    severity: Literal["info", "warn", "block"]
    detail: str


class QAReport(BaseModel):
    passed: bool
    checks: list[QACheck]
    revisions: int = 0


# --------------------------------------------------------------------------------------------------
# API payloads
# --------------------------------------------------------------------------------------------------


class ResolveRequest(BaseModel):
    candidate_id: str | None = None  # None + use_input=True => proceed with what the rep typed
    use_input: bool = False


class ReviewRequest(BaseModel):
    action: Literal["approve", "reject"]
    subject: str | None = None
    body: str | None = None
    note: str | None = None


class RegenerateRequest(BaseModel):
    hook_index: int | None = None  # index into alternatives; None = let the model retry
    instruction: str | None = None  # e.g. "shorter", "less formal"
