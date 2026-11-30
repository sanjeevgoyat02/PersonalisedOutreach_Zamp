import time

from fake_llm import load_scenarios
from fastapi.testclient import TestClient


def _wait(client, run_id, until=("awaiting_review", "needs_input", "do_not_send", "failed"), timeout=10):
    deadline = time.time() + timeout
    while time.time() < deadline:
        run = client.get(f"/api/runs/{run_id}").json()
        if run["status"] in until:
            return run
        time.sleep(0.05)
    raise AssertionError(f"run stuck in {run['status']}")


def test_create_run_review_and_dashboard(tmp_env):
    from app.main import app

    with TestClient(app) as client:
        happy = next(s for s in load_scenarios() if s["id"] == "happy_path")
        run_id = client.post("/api/runs", json=happy["prospect"]).json()["id"]
        run = _wait(client, run_id)
        assert run["status"] == "awaiting_review", run["error"]

        # Event log replays over SSE (follow=false so the stream ends after replay)
        text = client.get(f"/api/runs/{run_id}/events?follow=false").text
        seen = [ln.split(":", 1)[1].strip() for ln in text.splitlines() if ln.startswith("event:")]
        assert seen[0] == "run_started" and "stage_completed" in seen and seen[-1] == "run_completed"

        body = run["state"]["draft"]["body"].replace("Hi Priya", "Hey Priya")
        res = client.post(f"/api/runs/{run_id}/review", json={"action": "approve", "body": body})
        assert res.json()["status"] == "approved"

        stats = client.get("/api/stats").json()
        assert stats["by_status"]["approved"] == 1 and stats["edit_rate"] == 1.0
        assert client.get("/api/runs").json()[0]["hook"]


def test_resolve_endpoint_resumes(tmp_env):
    from app.main import app

    with TestClient(app) as client:
        amb = next(s for s in load_scenarios() if s["id"] == "ambiguous_identity")
        run_id = client.post("/api/runs", json=amb["prospect"]).json()["id"]
        assert _wait(client, run_id)["status"] == "needs_input"
        assert client.post(f"/api/runs/{run_id}/resolve", json={"candidate_id": "c1"}).json()["ok"]
        assert _wait(client, run_id, until=("awaiting_review", "failed"))["status"] == "awaiting_review"


def test_password_gate(tmp_env, monkeypatch):
    """Deployed demo: nothing but /login and /api/health is reachable without the shared password."""
    from app.config import get_settings
    from app.main import app

    monkeypatch.setenv("DEMO_PASSWORD", "s3cret")
    get_settings.cache_clear()
    with TestClient(app) as client:
        assert client.get("/api/health").status_code == 200  # platform health checks stay open
        assert client.get("/api/runs").status_code == 401
        assert client.post("/api/runs", json={"full_name": "Ab", "company": "C"}).status_code == 401
        assert client.get("/", follow_redirects=False).headers["location"] == "/login"
        bad = client.post("/login", content="password=nope", follow_redirects=False)
        assert bad.status_code == 401 and "hookline_auth" not in bad.cookies
        ok = client.post("/login", content="password=s3cret", follow_redirects=False)
        assert ok.status_code == 303 and "hookline_auth" in ok.cookies
        assert client.get("/api/runs").status_code == 200  # cookie now set on the client


def test_no_gate_when_password_unset(tmp_env):
    from app.main import app

    with TestClient(app) as client:
        assert client.get("/api/runs").status_code == 200


def test_password_gate_handles_non_ascii(tmp_env, monkeypatch):
    from app.config import get_settings
    from app.main import app

    monkeypatch.setenv("DEMO_PASSWORD", "pässwörd")
    get_settings.cache_clear()
    with TestClient(app) as client:
        assert client.post("/login", content="password=caf%C3%A9", follow_redirects=False).status_code == 401
        assert (
            client.post("/login", content="password=p%C3%A4ssw%C3%B6rd", follow_redirects=False).status_code
            == 303
        )


def test_queued_run_has_full_state_shape(tmp_env):
    """Live finding: a run waiting for a slot had state `{}` and the run page crashed on it."""
    from app.db import DB

    db = DB(tmp_env.db_path)
    run = db.get_run(db.create_run({"full_name": "Ab", "company": "C"}, "fake"))
    assert run["status"] == "queued"
    assert run["state"]["flags"] == [] and run["state"]["stages"] == {} and run["state"]["sources"] == []


def test_spa_route_cannot_read_files_outside_the_built_ui(tmp_env):
    """Security: encoded ../ in the SPA catch-all used to serve any file (config, DB, /proc/self/environ)."""
    from app.main import app

    with TestClient(app) as client:
        for url in (
            "/..%2F..%2Fconfig/seller_profile.yaml",
            "/%2e%2e/%2e%2e/config/seller_profile.yaml",
            "/..%2f..%2fbackend/pyproject.toml",
            "/..%2F..%2F..%2F..%2F..%2F..%2Fetc/passwd",
        ):
            r = client.get(url)
            assert "competitors" not in r.text and "[project]" not in r.text and "root:" not in r.text, url
        assert client.get("/api/does-not-exist").status_code == 404
        assert client.get("/api/does-not-exist").headers["content-type"].startswith("application/json")
        assert client.get("/runs/abc").status_code == 200  # SPA deep links still work
