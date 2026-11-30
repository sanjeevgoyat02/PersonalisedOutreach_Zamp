"""FastAPI entrypoint. `uvicorn app.main:app --reload` from backend/."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .api.imports import router as imports_router
from .api.runs import router as runs_router
from .auth import gate
from .auth import router as auth_router
from .config import get_settings
from .db import DB
from .events import EventBus
from .pipeline import Orchestrator

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    db = DB(settings.db_path)
    if n := db.mark_interrupted_runs():
        logging.getLogger("hookline").warning("Marked %d interrupted run(s) as failed", n)
    bus = EventBus()
    app.state.settings, app.state.db, app.state.bus = settings, db, bus
    app.state.orchestrator = Orchestrator(db, bus, settings)
    logging.getLogger("hookline").info("Hookline up · LLM_PROVIDER=%s", settings.llm_provider)
    yield


app = FastAPI(title="Hookline", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware, allow_origins=["http://localhost:5173"], allow_methods=["*"], allow_headers=["*"]
)
app.middleware("http")(gate)  # no-op unless DEMO_PASSWORD is set
app.include_router(auth_router)
app.include_router(runs_router)
app.include_router(imports_router)

# In production the built frontend is served from the same origin (single deploy, no CORS).
_dist = get_settings().frontend_dist
if _dist.exists():
    app.mount("/assets", StaticFiles(directory=_dist / "assets"), name="assets")

    _dist_root = _dist.resolve()

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        if path == "api" or path.startswith("api/"):
            raise HTTPException(404, "Not found")  # unknown API routes are JSON 404s, not the SPA
        # Only ever serve files that resolve INSIDE frontend/dist: encoded "../" (e.g. ..%2F) must not walk
        # out to config/, data/ (the run DB) or /proc/self/environ (API keys).
        candidate = (_dist / path).resolve()
        if path and candidate.is_file() and candidate.is_relative_to(_dist_root):
            return FileResponse(candidate)
        return FileResponse(_dist / "index.html")
