"""Bulk inputs: a CSV lead list or a PDF (event attendee list, LinkedIn "Save to PDF" profile).

Nothing here starts research. Imports produce a *preview*: rows the rep checks and confirms, each with any
issues code found. Only confirmed rows become runs (POST /api/batches).

LLM proposes, code decides: for PDFs the model proposes the people it sees, but code only accepts a name
that literally appears in the PDF's text, so a model can't invent a prospect from a document.
"""

from __future__ import annotations

import csv
import io
import re
import unicodedata
from datetime import UTC, datetime, timedelta
from typing import Any

from pydantic import BaseModel

from .models import ProspectInput
from .seller import SellerProfile, normalise_company

MAX_ROWS = 25  # per batch: every row is a live research run on a rate-limited free tier
RECENT_DAYS = 7

# Header aliases seen in CRM / event-tool exports (lower-cased, punctuation-free).
ALIASES = {
    "full_name": {"name", "full name", "fullname", "contact", "contact name", "prospect", "person"},
    "first_name": {"first name", "firstname", "first", "given name"},
    "last_name": {"last name", "lastname", "last", "surname", "family name"},
    "company": {"company", "company name", "organization", "organisation", "account", "account name", "employer"},
    "title": {"title", "job title", "role", "position", "designation"},
    "company_domain": {"domain", "company domain", "website", "company website", "url", "web"},
    "linkedin_url": {"linkedin", "linkedin url", "linkedin profile", "profile url"},
    "rep_notes": {"notes", "note", "rep notes", "comments", "context"},
}  # fmt: skip


class ImportRow(BaseModel):
    row: int  # 1-based position in the source (CSV data row / PDF order)
    prospect: dict[str, Any]
    issues: list[str] = []  # plain-English, shown in the preview
    blocking: bool = False  # can't be run as-is (missing fields, not in the PDF text, …)
    selected: bool = True  # the preview's default checkbox state


class ImportPreview(BaseModel):
    source: str  # "csv" | "pdf"
    rows: list[ImportRow]
    notes: list[str] = []


# ------------------------------------------------------------------------------------------- CSV
def _key(header: str) -> str | None:
    h = re.sub(r"[^a-z0-9 ]", " ", header.lower()).strip()
    h = re.sub(r"\s+", " ", h)
    return next((field for field, names in ALIASES.items() if h in names), None)


def parse_csv(text: str) -> tuple[list[dict[str, Any]], list[str]]:
    """Rows as prospect dicts + notes. Accepts comma/semicolon/tab files with a header row."""
    text = text.lstrip("﻿")
    if not text.strip():
        return [], ["The file is empty."]
    try:
        dialect = csv.Sniffer().sniff(text[:4096], delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel
    reader = csv.reader(io.StringIO(text), dialect)
    header = next(reader, [])
    mapping = {i: _key(h) for i, h in enumerate(header)}
    notes = []
    if not any(f in mapping.values() for f in ("full_name", "first_name")):
        notes.append("No name column found (expected e.g. 'Name' or 'First Name' + 'Last Name').")
    if "company" not in mapping.values():
        notes.append("No company column found (expected e.g. 'Company' or 'Organization').")
    unused = [h for i, h in enumerate(header) if not mapping[i] and h.strip()]
    if unused:
        notes.append(f"Ignored columns: {', '.join(unused)}")

    rows = []
    for values in reader:
        if not any(v.strip() for v in values):
            continue
        rec: dict[str, Any] = {}
        for i, v in enumerate(values):
            if (field := mapping.get(i)) and v.strip():
                rec[field] = " ".join(v.split())
        if not rec.get("full_name") and (rec.get("first_name") or rec.get("last_name")):
            rec["full_name"] = f"{rec.get('first_name', '')} {rec.get('last_name', '')}".strip()
        rec.pop("first_name", None)
        rec.pop("last_name", None)
        rows.append(rec)
    return rows, notes


# ------------------------------------------------------------------------------------------- PDF
def pdf_text(data: bytes) -> str:
    from pypdf import PdfReader
    from pypdf.errors import PdfReadError

    try:
        reader = PdfReader(io.BytesIO(data))
        text = "\n".join((page.extract_text() or "") for page in reader.pages[:20])
        return unicodedata.normalize("NFKC", text)  # PDF ligatures: "ﬁ" -> "fi", so names match
    except (PdfReadError, ValueError, KeyError) as e:
        raise ValueError(f"Couldn't read this PDF ({type(e).__name__}).") from e


class ExtractedProspect(BaseModel):
    """LLM-facing: one person found in a document."""

    full_name: str
    company: str | None = None
    title: str | None = None
    company_domain: str | None = None
    linkedin_url: str | None = None


class ExtractedProspects(BaseModel):
    prospects: list[ExtractedProspect]
    notes: str | None = None


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^\w ]", " ", s.lower())).strip()


def name_in_text(name: str, text: str) -> bool:
    """Every word of the name appears in the document (order/line breaks may differ in PDF text)."""
    words = _norm(text).split()
    bag = set(words)
    return bool(name.strip()) and all(w in bag for w in _norm(name).split())


# ------------------------------------------------------------------------------------ validation
def validate(
    rows: list[dict[str, Any]],
    seller: SellerProfile,
    recent_runs: list[dict],
    source_text: str | None = None,
    now: datetime | None = None,
) -> list[ImportRow]:
    """Code-side checks on every row before any research is spent."""
    from .pipeline.stages.intake import exclusion_reason

    now = now or datetime.now(UTC)
    recent = {}
    for r in recent_runs:
        p = r["prospect"]
        try:
            created = datetime.fromisoformat(r["created_at"])
        except ValueError:
            continue
        if now - created <= timedelta(days=RECENT_DAYS):
            recent.setdefault((_norm(p.get("full_name", "")), normalise_company(p.get("company", ""))), r)

    out, seen = [], set()
    for i, rec in enumerate(rows, start=1):
        issues, blocking = [], False
        prospect = {k: v for k, v in rec.items() if v not in (None, "")}
        if not prospect.get("full_name"):
            issues.append("Missing name")
            blocking = True
        if not prospect.get("company"):
            issues.append("Missing company")
            blocking = True
        if not blocking:
            try:
                prospect = ProspectInput.model_validate(prospect).model_dump(exclude_none=True)
            except Exception as e:  # noqa: BLE001 — surface the validation problem on the row
                issues.append(f"Invalid: {str(e).splitlines()[0][:80]}")
                blocking = True
        if (
            source_text is not None
            and prospect.get("full_name")
            and not name_in_text(prospect["full_name"], source_text)
        ):
            issues.append("Name not found in the PDF text — the AI may have misread it")
            blocking = True

        key = (_norm(prospect.get("full_name", "")), normalise_company(prospect.get("company", "")))
        selected = not blocking
        if not blocking and key in seen:
            issues.append("Duplicate of an earlier row")
            selected = False
        seen.add(key)
        if not blocking and (reason := _exclusion(prospect, seller, exclusion_reason)):
            issues.append(f"Will be stopped at intake: {reason}")
            selected = False
        if not blocking and (prev := recent.get(key)):
            issues.append(
                f"Already researched in the last {RECENT_DAYS} days (status: {prev['status'].replace('_', ' ')})"
            )
            selected = False
        out.append(ImportRow(row=i, prospect=prospect, issues=issues, blocking=blocking, selected=selected))
    return out


class _SellerCtx:
    def __init__(self, seller: SellerProfile):
        self.seller = seller


def _exclusion(prospect: dict, seller: SellerProfile, fn) -> str | None:
    from .pipeline.stages.intake import normalise_domain

    return fn(_SellerCtx(seller), prospect["company"], normalise_domain(prospect.get("company_domain")))
