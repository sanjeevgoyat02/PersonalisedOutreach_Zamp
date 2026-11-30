from __future__ import annotations

import asyncio
import json
from collections import Counter

import yaml
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse

from ..db import now_iso
from ..models import ProspectInput, RegenerateRequest, ResolveRequest, ReviewRequest, RunStatus
from ..pipeline import STAGE_INDEX, STAGES

router = APIRouter(prefix="/api")
TERMINAL = {"awaiting_review", "approved", "rejected", "do_not_send", "failed", "needs_input"}


def _deps(request: Request):
    st = request.app.state
    return st.db, st.bus, st.orchestrator, st.settings


def _get_or_404(db, run_id: str) -> dict:
    run = db.get_run(run_id)
    if not run:
        raise HTTPException(404, "Run not found")
    return run


def summarise(run: dict) -> dict:
    """Compact row for the dashboard table."""
    st = run["state"]
    hook = (st.get("hook_choice") or {}).get("primary") or {}
    draft = st.get("draft") or {}
    target = st.get("target") or {}
    return {
        "id": run["id"],
        "created_at": run["created_at"],
        "status": run["status"],
        "mode": run["mode"],
        "prospect": run["prospect"],
        "resolved_company": target.get("company"),
        "resolved_title": target.get("title"),
        "current_stage": run["current_stage"],
        "hook": hook.get("angle"),
        "personalisation_level": hook.get("personalisation_level"),
        "confidence": hook.get("confidence"),
        "subject": (draft.get("subject_lines") or [None])[0],
        "flags": [f["code"] for f in st.get("flags", [])],
        "signals": len(st.get("signals", [])),
        "duration_ms": run["duration_ms"],
        "cost_usd": (st.get("usage") or {}).get("cost_usd"),
        "error": run["error"],
        "batch_id": run.get("batch_id"),
    }


# ------------------------------------------------------------------------------------------ meta
@router.get("/health")
def health(request: Request):
    _, _, _, s = _deps(request)
    key = s.gemini_api_key if s.llm_provider == "gemini" else s.anthropic_api_key
    return {"ok": True, "llm_provider": s.llm_provider, "has_api_key": bool(key)}


@router.get("/stages")
def stages():
    return [s.meta() for s in STAGES]


@router.get("/demo-prospects")
def demo_prospects(request: Request):
    """Real, public prospects prepared for the demo: happy path + one per edge case (config file)."""
    _, _, _, s = _deps(request)
    if not s.demo_prospects_path.exists():
        return []
    return yaml.safe_load(s.demo_prospects_path.read_text()) or []


# ------------------------------------------------------------------------------------------ runs
@router.post("/runs", status_code=201)
async def create_run(prospect: ProspectInput, request: Request):
    db, _, orch, s = _deps(request)
    run_id = db.create_run(prospect.model_dump(), s.llm_provider)
    orch.launch(run_id)
    return {"id": run_id}


@router.get("/runs")
def list_runs(request: Request, status: str | None = None, q: str | None = None, batch: str | None = None):
    db, *_ = _deps(request)
    return [summarise(r) for r in db.list_runs(status=status, q=q, batch=batch)]


@router.get("/runs/{run_id}")
def get_run(run_id: str, request: Request):
    db, *_ = _deps(request)
    return _get_or_404(db, run_id)


@router.get("/stats")
def stats(request: Request):
    db, *_ = _deps(request)
    runs = db.list_runs(limit=1000)
    by_status = Counter(r["status"] for r in runs)
    reviewed = [r for r in runs if r["status"] in ("approved", "rejected")]
    approved = [r for r in runs if r["status"] == "approved"]
    durations = [r["duration_ms"] for r in runs if r["duration_ms"]]
    levels = Counter(
        ((r["state"].get("hook_choice") or {}).get("primary") or {}).get("personalisation_level")
        for r in runs
    )
    flags = Counter(f["code"] for r in runs for f in r["state"].get("flags", []))
    return {
        "total": len(runs),
        "by_status": dict(by_status),
        "approval_rate": round(len(approved) / len(reviewed), 2) if reviewed else None,
        "edit_rate": (
            round(
                sum(1 for r in approved if (r["state"].get("review") or {}).get("edited")) / len(approved), 2
            )
            if approved
            else None
        ),
        "avg_duration_ms": int(sum(durations) / len(durations)) if durations else None,
        "personalisation_mix": {k: v for k, v in levels.items() if k},
        "top_flags": dict(flags.most_common(8)),
        "total_cost_usd": round(sum((r["state"].get("usage") or {}).get("cost_usd", 0) for r in runs), 2),
    }


# ----------------------------------------------------------------------------- human in the loop
@router.post("/runs/{run_id}/resolve")
async def resolve(run_id: str, body: ResolveRequest, request: Request):
    db, _, orch, _ = _deps(request)
    run = _get_or_404(db, run_id)
    if run["status"] != RunStatus.needs_input.value:
        raise HTTPException(409, f"Run is {run['status']}, not waiting for input")
    state = run["state"]
    if body.use_input:
        state["resolution_choice"] = "use_input"
    else:
        cands = (state.get("resolution") or {}).get("candidates", [])
        match = next((c for c in cands if c["id"] == body.candidate_id), None)
        if not match:
            raise HTTPException(400, "Unknown candidate_id")
        state["resolution_choice"] = match
    db.update_run(run_id, state=state, status=RunStatus.queued.value)
    orch.launch(run_id, start=run["resume_index"] or STAGE_INDEX["resolve"])
    return {"ok": True}


@router.post("/runs/{run_id}/review")
async def review(run_id: str, body: ReviewRequest, request: Request):
    db, bus, _, _ = _deps(request)
    run = _get_or_404(db, run_id)
    if run["status"] != RunStatus.awaiting_review.value:
        raise HTTPException(409, f"Run is {run['status']}, not awaiting review")
    state = run["state"]
    draft = state.get("draft") or {}
    orig_subject = (draft.get("subject_lines") or [""])[0]
    final_subject, final_body = body.subject or orig_subject, body.body or draft.get("body", "")
    state["review"] = {
        "action": body.action,
        "note": body.note,
        "final_subject": final_subject,
        "final_body": final_body,
        "edited": final_body.strip() != draft.get("body", "").strip() or final_subject != orig_subject,
        "at": now_iso(),
    }
    status = RunStatus.approved if body.action == "approve" else RunStatus.rejected
    db.update_run(run_id, state=state, status=status.value)
    event = db.append_event(
        run_id, "review_submitted", None, f"Rep {status.value} the draft", state["review"]
    )
    bus.publish(run_id, event)
    # NOTE: approving never sends anything. Export/copy happens client-side. That's the point.
    return {"ok": True, "status": status.value}


@router.post("/runs/{run_id}/regenerate")
async def regenerate(run_id: str, body: RegenerateRequest, request: Request):
    db, _, orch, _ = _deps(request)
    run = _get_or_404(db, run_id)
    if run["status"] not in (RunStatus.awaiting_review.value, RunStatus.rejected.value):
        raise HTTPException(409, f"Can't regenerate a run that is {run['status']}")
    state = run["state"]
    alts = ((state.get("hook_choice") or {}).get("alternatives")) or []
    if body.hook_index is not None:
        if not 0 <= body.hook_index < len(alts):
            raise HTTPException(400, "hook_index out of range")
        state["forced_hook_index"] = body.hook_index
    state["draft_instruction"] = body.instruction
    state.pop("review", None)
    db.update_run(run_id, state=state, status=RunStatus.queued.value)
    orch.launch(run_id, start=STAGE_INDEX["hook"] if body.hook_index is not None else STAGE_INDEX["draft"])
    return {"ok": True}


# ------------------------------------------------------------------------------------------ SSE
@router.get("/runs/{run_id}/events")
async def events(run_id: str, request: Request, follow: bool = True):
    """SSE stream: replays the persisted log, then follows live events (follow=false: replay only)."""
    db, bus, _, _ = _deps(request)
    _get_or_404(db, run_id)
    q = bus.subscribe(run_id)  # subscribe BEFORE replay so nothing falls in the gap

    def fmt(ev: dict) -> str:
        return f"id: {ev['seq']}\nevent: {ev['type']}\ndata: {json.dumps(ev, default=str)}\n\n"

    async def gen():
        try:
            last = int(request.headers.get("last-event-id") or 0)
            for ev in db.list_events(run_id, after=last):
                last = ev["seq"]
                yield fmt(ev)
            while follow:
                if await request.is_disconnected():
                    break
                try:
                    ev = await asyncio.wait_for(q.get(), timeout=15)
                except TimeoutError:
                    yield ": keepalive\n\n"
                    continue
                if ev["seq"] <= last:
                    continue
                last = ev["seq"]
                yield fmt(ev)
        finally:
            bus.unsubscribe(run_id, q)

    return StreamingResponse(
        gen(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
