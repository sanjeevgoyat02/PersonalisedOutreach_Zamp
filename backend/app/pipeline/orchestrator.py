"""Runs stages in order, persists state after every stage, emits events for the live view, and
handles pause/resume (needs_input), early stop (do_not_send) and failures."""

from __future__ import annotations

import asyncio
import logging
import time
import traceback

from ..config import Settings
from ..db import DB, now_iso
from ..events import EventBus
from ..llm import build_llm
from ..models import ProspectInput, RunStatus
from ..seller import load_seller_profile
from .context import RunContext
from .stages import STAGES

log = logging.getLogger("hookline.orchestrator")


class Orchestrator:
    def __init__(self, db: DB, bus: EventBus, settings: Settings):
        self.db, self.bus, self.s = db, bus, settings
        self._tasks: set[asyncio.Task] = set()
        # Runs share one API key: cap concurrency so a burst of runs queues instead of hitting 429s.
        self._live_slots = asyncio.Semaphore(settings.max_concurrent_live_runs)

    def launch(self, run_id: str, start: int = 0) -> asyncio.Task:
        task = asyncio.create_task(self.execute(run_id, start))
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)
        return task

    async def execute(self, run_id: str, start: int = 0) -> None:
        run = self.db.get_run(run_id)
        assert run, f"run {run_id} not found"
        if self._live_slots.locked():
            event = self.db.append_event(
                run_id,
                "stage_log",
                None,
                "Waiting for a free live-research slot (other runs in progress)",
                None,
            )
            self.bus.publish(run_id, event)
        async with self._live_slots:
            await self._execute(run_id, start)

    async def _execute(self, run_id: str, start: int = 0) -> None:
        run = self.db.get_run(run_id)
        assert run, f"run {run_id} not found"
        prospect = ProspectInput.model_validate(run["prospect"])
        ctx = RunContext(
            run_id=run_id,
            prospect=prospect,
            state=run["state"],
            seller=load_seller_profile(self.s.seller_profile_path),
            llm=build_llm(self.s),
            settings=self.s,
            db=self.db,
            bus=self.bus,
        )
        self.db.update_run(run_id, status=RunStatus.running.value, error=None)
        await ctx.emit(
            "run_resumed" if start else "run_started", f"Starting at stage {STAGES[start].label}", stage=None
        )
        t_run = time.monotonic()

        for i in range(start, len(STAGES)):
            stage = STAGES[i]
            ctx.stage = stage.name
            rec = {"status": "running", "started_at": now_iso(), "summary": None, "duration_ms": None}
            ctx.state["stages"][stage.name] = rec
            self.db.update_run(run_id, current_stage=stage.name, state=ctx.state)
            await ctx.emit("stage_started", stage.label, stage.meta())
            t0 = time.monotonic()
            try:
                result = await asyncio.wait_for(stage.run(ctx), timeout=self.s.stage_timeout_s)
            except Exception as e:  # noqa: BLE001 — any stage failure fails the run, visibly
                msg = "Stage timed out" if isinstance(e, TimeoutError) else f"{type(e).__name__}: {e}"
                log.error("run %s stage %s failed\n%s", run_id, stage.name, traceback.format_exc())
                rec.update(status="failed", summary=msg, duration_ms=int((time.monotonic() - t0) * 1000))
                ctx.save()
                self._finish(run_id, ctx, RunStatus.failed, t_run, error=f"[{stage.name}] {msg}")
                await ctx.emit("stage_completed", msg, {"status": "failed"})
                await ctx.emit("run_failed", msg, stage=None)
                return

            rec.update(
                status=result.status,
                summary=result.summary,
                output=result.output,
                duration_ms=int((time.monotonic() - t0) * 1000),
            )
            ctx.save()
            await ctx.emit(
                "stage_completed",
                result.summary,
                {"status": result.status, "duration_ms": rec["duration_ms"]},
            )

            if result.status == "needs_input":
                self._finish(run_id, ctx, RunStatus.needs_input, t_run, resume_index=i)
                await ctx.emit("run_paused", result.summary, result.output, stage=None)
                return
            if result.status == "stop":
                self._finish(run_id, ctx, RunStatus.do_not_send, t_run)
                await ctx.emit(
                    "run_completed", result.summary, {"status": RunStatus.do_not_send.value}, stage=None
                )
                return

        ctx.stage = None
        self._finish(run_id, ctx, RunStatus.awaiting_review, t_run)
        await ctx.emit(
            "run_completed", "Draft ready for review", {"status": RunStatus.awaiting_review.value}, stage=None
        )

    def _finish(
        self,
        run_id: str,
        ctx: RunContext,
        status: RunStatus,
        t_run: float,
        error: str | None = None,
        resume_index=None,
    ) -> None:
        ctx.state["elapsed_ms"] = ctx.state.get("elapsed_ms", 0) + int((time.monotonic() - t_run) * 1000)
        self.db.update_run(
            run_id,
            status=status.value,
            state=ctx.state,
            error=error,
            resume_index=resume_index,
            current_stage=None if status != RunStatus.needs_input else ctx.stage,
            duration_ms=ctx.state["elapsed_ms"],
        )
