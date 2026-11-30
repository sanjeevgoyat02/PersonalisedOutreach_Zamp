"""Bulk inputs: CSV / PDF → preview (nothing runs) → confirmed rows become a batch of runs."""

from __future__ import annotations

import base64
import binascii
from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from ..importers import MAX_ROWS, ExtractedProspects, ImportPreview, parse_csv, pdf_text, validate
from ..llm import build_llm, render_prompt
from ..models import ProspectInput
from ..seller import load_seller_profile

router = APIRouter(prefix="/api")
MAX_CSV_BYTES = 1_000_000
MAX_PDF_BYTES = 8_000_000
MAX_PDF_CHARS = 30_000


def _deps(request: Request):
    st = request.app.state
    return st.db, st.orchestrator, st.settings


class CsvImport(BaseModel):
    filename: str | None = None
    text: str = Field(max_length=MAX_CSV_BYTES)


class PdfImport(BaseModel):
    filename: str | None = None
    data_base64: str


class BatchCreate(BaseModel):
    label: str = Field(min_length=1, max_length=120)
    source: Literal["csv", "pdf", "form"] = "csv"
    prospects: list[ProspectInput] = Field(min_length=1)


class _ImportCtx:
    """Minimal LLM context for a one-off call outside a run (PDF reading)."""

    stage = "import"

    def __init__(self) -> None:
        self.state: dict = {}
        self.logs: list[str] = []
        self.usage = [0, 0]

    async def log(self, message: str, data: Any = None) -> None:
        self.logs.append(message)

    def add_usage(self, model: str, input_tokens: int, output_tokens: int, web_searches: int = 0) -> None:
        self.usage[0] += input_tokens
        self.usage[1] += output_tokens


def _recent(db) -> list[dict]:
    return db.list_runs(limit=1000)


@router.post("/import/csv", response_model=ImportPreview)
def import_csv(body: CsvImport, request: Request) -> ImportPreview:
    db, _, s = _deps(request)
    rows, notes = parse_csv(body.text)
    if not rows:
        raise HTTPException(400, notes[0] if notes else "No rows found in the CSV.")
    if len(rows) > MAX_ROWS:
        notes.append(f"Only the first {MAX_ROWS} rows are shown: each row is a live research run.")
        rows = rows[:MAX_ROWS]
    preview = validate(rows, load_seller_profile(s.seller_profile_path), _recent(db))
    return ImportPreview(source="csv", rows=preview, notes=notes)


async def extract_prospects(text: str, settings) -> tuple[ExtractedProspects, list[str]]:
    """The model proposes the people in the document. (Monkeypatched in tests.)"""
    ctx = _ImportCtx()
    prompt = render_prompt("pdf_prospects", text=text[:MAX_PDF_CHARS])
    result = await build_llm(settings).complete_json(
        "pdf_prospects", prompt, ExtractedProspects, ctx, tier="fast"
    )
    return result, ctx.logs


@router.post("/import/pdf", response_model=ImportPreview)
async def import_pdf(body: PdfImport, request: Request) -> ImportPreview:
    db, _, s = _deps(request)
    try:
        data = base64.b64decode(body.data_base64, validate=True)
    except (binascii.Error, ValueError) as e:
        raise HTTPException(400, "The upload wasn't a valid file.") from e
    if len(data) > MAX_PDF_BYTES:
        raise HTTPException(413, f"PDF is larger than {MAX_PDF_BYTES // 1_000_000} MB.")
    if not data.startswith(b"%PDF"):
        raise HTTPException(400, "That file isn't a PDF.")
    try:
        text = pdf_text(data)
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    if len(text.strip()) < 20:
        raise HTTPException(
            400, "This PDF has no readable text (probably a scanned image). Export it as text/CSV instead."
        )
    extracted, _ = await extract_prospects(text, s)
    notes = [extracted.notes] if extracted.notes else []
    rows = [p.model_dump(exclude_none=True) for p in extracted.prospects]
    if not rows:
        raise HTTPException(400, "No people found in this PDF.")
    if len(rows) > MAX_ROWS:
        notes.append(f"Only the first {MAX_ROWS} people are shown: each one is a live research run.")
        rows = rows[:MAX_ROWS]
    preview = validate(rows, load_seller_profile(s.seller_profile_path), _recent(db), source_text=text)
    return ImportPreview(source="pdf", rows=preview, notes=notes)


@router.post("/batches", status_code=201)
async def create_batch(body: BatchCreate, request: Request) -> dict:
    db, orch, s = _deps(request)
    if len(body.prospects) > MAX_ROWS:
        raise HTTPException(400, f"At most {MAX_ROWS} prospects per batch.")
    batch_id = db.create_batch(body.label, body.source)
    run_ids = []
    for p in body.prospects:
        run_id = db.create_run(p.model_dump(), s.llm_provider, batch_id=batch_id)
        orch.launch(run_id)  # runs queue behind MAX_CONCURRENT_LIVE_RUNS + rate pacing
        run_ids.append(run_id)
    return {"id": batch_id, "run_ids": run_ids}


@router.get("/batches")
def list_batches(request: Request) -> list[dict]:
    db, _, _ = _deps(request)
    return db.list_batches()
