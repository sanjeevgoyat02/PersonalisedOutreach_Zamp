"""CSV / PDF inputs: parsing, code-side row checks, preview endpoints, batches."""

import base64
import time
from datetime import UTC, datetime
from pathlib import Path

from fastapi.testclient import TestClient

from app.importers import ExtractedProspect, ExtractedProspects, name_in_text, parse_csv, pdf_text, validate
from app.seller import load_seller_profile

ROOT = Path(__file__).resolve().parents[2]
SAMPLE_CSV = (ROOT / "samples" / "prospects.csv").read_text()
SAMPLE_PDF = (ROOT / "samples" / "prospect_list.pdf").read_bytes()
TEST_PDF = (Path(__file__).parent / "fixtures" / "attendees.pdf").read_bytes()


def seller():
    return load_seller_profile(ROOT / "config" / "seller_profile.yaml")


def test_csv_header_aliases_and_first_last_names():
    rows, notes = parse_csv(
        "﻿First Name;Last Name;Organisation;Job Title;Shoe size\nAna;Lima;Acme Co;CFO;9\n\n"
    )
    assert rows == [{"full_name": "Ana Lima", "company": "Acme Co", "title": "CFO"}]
    assert any("Shoe size" in n for n in notes)  # unknown columns are reported, not silently dropped


def test_csv_without_name_or_company_columns_explains():
    _rows, notes = parse_csv("Email,Phone\na@b.c,123\n")
    assert any("No name column" in n for n in notes) and any("No company column" in n for n in notes)


def test_sample_csv_rows_are_checked_before_any_spend():
    rows, _ = parse_csv(SAMPLE_CSV)
    out = validate(rows, seller(), recent_runs=[])
    by_name = [(r.prospect.get("full_name"), r.selected, r.issues) for r in out]
    assert by_name[0][1] and by_name[1][1] and by_name[2][1]  # Rouquet, Chan, Steckelberg ready to run
    assert not by_name[3][1] and "Duplicate" in by_name[3][2][0]  # second Rouquet row
    assert not by_name[4][1] and "competitor" in by_name[4][2][0]  # Tipalti
    assert out[5].blocking and "Missing company" in out[5].issues  # Priya Raman, no company
    assert sum(r.selected for r in out) == 3


def test_recently_researched_prospect_is_flagged():
    rows, _ = parse_csv(SAMPLE_CSV)
    recent = [{"prospect": {"full_name": "Kelly Steckelberg", "company": "Canva"}, "status": "approved",
               "created_at": datetime.now(UTC).isoformat()}]  # fmt: skip
    out = validate(rows, seller(), recent_runs=recent)
    assert not out[2].selected and "Already researched" in out[2].issues[0]


def test_pdf_text_and_name_grounding():
    text = pdf_text(SAMPLE_PDF)
    assert "Jerome Rouquet" in text and "Chief Financial Officer" in text  # ligature "ﬁ" normalised
    assert name_in_text("Kelly Steckelberg", text) and not name_in_text("Satya Nadella", text)
    extracted = [
        {"full_name": "Kelly Steckelberg", "company": "Canva"},
        {"full_name": "Satya Nadella", "company": "Microsoft"},
    ]
    out = validate(extracted, seller(), recent_runs=[], source_text=text)
    assert out[0].selected and out[1].blocking and "not found in the PDF" in out[1].issues[0]


def _client(monkeypatch, people):
    from app.api import imports

    async def fake_extract(text, settings):
        return ExtractedProspects(
            prospects=[ExtractedProspect(**p) for p in people], notes="2 people found"
        ), []

    monkeypatch.setattr(imports, "extract_prospects", fake_extract)
    from app.main import app

    return TestClient(app)


def test_import_endpoints_preview_only(tmp_env, monkeypatch):
    people = [{"full_name": "Priya Raman", "company": "Northwind Logistics", "title": "VP Finance"},
              {"full_name": "Invented Person", "company": "Nowhere"}]  # fmt: skip
    with _client(monkeypatch, people) as client:
        csv_res = client.post("/api/import/csv", json={"text": SAMPLE_CSV}).json()
        assert csv_res["source"] == "csv" and len(csv_res["rows"]) == 6
        pdf = client.post("/api/import/pdf", json={"data_base64": base64.b64encode(TEST_PDF).decode()}).json()
        assert [r["selected"] for r in pdf["rows"]] == [True, False]  # the invented person isn't in the PDF
        assert client.get("/api/runs").json() == []  # previews never start research
        assert (
            client.post(
                "/api/import/pdf", json={"data_base64": base64.b64encode(b"hello").decode()}
            ).status_code
            == 400
        )
        assert client.post("/api/import/pdf", json={"data_base64": "!!not base64!!"}).status_code == 400
        assert client.post("/api/import/csv", json={"text": ""}).status_code == 400


def test_batch_creates_runs_and_filters(tmp_env, monkeypatch):
    from fake_llm import load_scenarios

    with _client(monkeypatch, []) as client:
        sc = {s["id"]: s["prospect"] for s in load_scenarios()}
        res = client.post("/api/batches", json={"label": "Q1 list", "source": "csv",
                                                "prospects": [sc["happy_path"], sc["excluded_account"]]})  # fmt: skip
        assert res.status_code == 201 and len(res.json()["run_ids"]) == 2
        batch = res.json()["id"]
        deadline = time.time() + 10
        while time.time() < deadline:
            rows = client.get(f"/api/runs?batch={batch}").json()
            if all(r["status"] not in ("queued", "running") for r in rows):
                break
            time.sleep(0.1)
        assert sorted(r["status"] for r in rows) == ["awaiting_review", "do_not_send"]
        assert all(r["batch_id"] == batch for r in rows)
        b = client.get("/api/batches").json()[0]
        assert b["label"] == "Q1 list" and b["total"] == 2
        assert client.post("/api/batches", json={"label": "x", "prospects": []}).status_code == 422
