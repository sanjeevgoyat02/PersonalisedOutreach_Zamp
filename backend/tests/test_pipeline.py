"""End-to-end pipeline tests, offline (fake LLM, tests/fixtures/scenarios). One per edge case and per
branch: if they pass, the pipeline's own logic behaves as designed for every scenario."""

import asyncio

from fake_llm import ACTIVE_DIR, load_scenarios  # noqa: F401

from app.db import DB
from app.events import EventBus
from app.pipeline import STAGE_INDEX, Orchestrator


def _scenario(settings, sid):
    return next(s for s in load_scenarios() if s["id"] == sid)


def _fixtures_dir():
    import fake_llm

    return fake_llm.ACTIVE_DIR


async def _run(settings, sid):
    db, bus = DB(settings.db_path), EventBus()
    orch = Orchestrator(db, bus, settings)
    run_id = db.create_run(_scenario(settings, sid)["prospect"], "fake")
    await orch.execute(run_id)
    return db, orch, run_id, db.get_run(run_id)


def flags(run):
    return {f["code"] for f in run["state"]["flags"]}


def test_happy_path(tmp_env):
    _, _, _, run = asyncio.run(_run(tmp_env, "happy_path"))
    assert run["status"] == "awaiting_review", run["error"]
    st = run["state"]
    assert st["hook_choice"]["primary"]["personalisation_level"] == "person"
    assert st["qa"]["passed"]
    stale = [s for s in st["scored_signals"] if s["stale"]]
    assert stale and not stale[0]["eligible"]  # the 2025 award is dropped as stale
    assert all(rec["status"] in ("ok", "warn") for rec in st["stages"].values())


def test_ambiguous_identity_pauses_then_resumes(tmp_env):
    db, orch, run_id, run = asyncio.run(_run(tmp_env, "ambiguous_identity"))
    assert run["status"] == "needs_input"
    assert run["resume_index"] == STAGE_INDEX["resolve"]
    assert "IDENTITY_AMBIGUOUS" in flags(run)

    # Rep picks Atlas Robotics
    state = run["state"]
    state["resolution_choice"] = next(c for c in state["resolution"]["candidates"] if c["id"] == "c1")
    db.update_run(run_id, state=state)
    asyncio.run(orch.execute(run_id, start=run["resume_index"]))
    run = db.get_run(run_id)
    assert run["status"] == "awaiting_review", run["error"]
    assert run["state"]["target"]["company"] == "Atlas Robotics"


def test_role_change_retargets(tmp_env):
    _, _, _, run = asyncio.run(_run(tmp_env, "role_change"))
    assert run["status"] == "awaiting_review", run["error"]
    assert "ROLE_CHANGE_DETECTED" in flags(run)
    assert run["state"]["target"]["company"] == "Copperleaf Health"


def test_sensitive_signal_suppressed(tmp_env):
    _, _, _, run = asyncio.run(_run(tmp_env, "sensitive_signal"))
    assert run["status"] == "awaiting_review", run["error"]
    assert "SENSITIVE_SIGNAL_SUPPRESSED" in flags(run)
    layoffs = next(s for s in run["state"]["scored_signals"] if s["type"] == "layoffs")
    assert not layoffs["eligible"]
    assert "layoff" not in run["state"]["draft"]["body"].lower()


def test_thin_signal_falls_back_and_drops_hallucination(tmp_env):
    _, _, _, run = asyncio.run(_run(tmp_env, "thin_signal"))
    assert run["status"] == "awaiting_review", run["error"]
    f = flags(run)
    assert "LOW_SIGNAL" in f and "UNGROUNDED_SIGNAL_DROPPED" in f
    series_a = next(s for s in run["state"]["scored_signals"] if s["type"] == "funding")
    assert not series_a["grounded"] and not series_a["eligible"]


def test_excluded_account_stops_before_research(tmp_env):
    _, _, _, run = asyncio.run(_run(tmp_env, "excluded_account"))
    assert run["status"] == "do_not_send"
    assert "EXCLUDED_ACCOUNT" in flags(run)
    assert "research" not in run["state"]["stages"]


# ------------------------------------------------------------------ branches behind the 4 edge cases
import json


def _variant(settings, base_file, new_name, mutate):
    """Write a derived scenario (unique prospect name) into the test's fixtures copy."""
    sc = json.loads((_fixtures_dir() / base_file).read_text())
    sc["id"] = new_name.lower().replace(" ", "_")
    sc["prospect"]["full_name"] = new_name
    mutate(sc["responses"])
    (_fixtures_dir() / f"zz_{sc['id']}.json").write_text(json.dumps(sc))
    return sc["id"]


def _resume(db, orch, run_id, start, **state_updates):
    state = db.get_run(run_id)["state"]
    state.update(state_updates)
    db.update_run(run_id, state=state)
    asyncio.run(orch.execute(run_id, start=start))
    return db.get_run(run_id)


def test_ec3_only_sensitive_news_recommends_not_sending(fx_env):
    def only_layoffs(r):
        r["research"]["signals"] = r["research"]["signals"][:1]
        r["score"]["judgements"] = r["score"]["judgements"][:1]

    sid = _variant(fx_env, "04_sensitive_signal.json", "Only Layoffs", only_layoffs)
    _, _, _, run = asyncio.run(_run(fx_env, sid))
    assert run["status"] == "do_not_send"
    assert {"SENSITIVE_SIGNAL_SUPPRESSED", "BAD_TIMING"} <= flags(run)
    assert "draft" not in run["state"]["stages"]


def test_ec2_move_into_existing_customer_stops(fx_env):
    def to_customer(r):
        r["resolve"]["role_change"]["current_company"] = "Fernwood Health"

    sid = _variant(fx_env, "03_role_change.json", "Moved To Customer", to_customer)
    _, _, _, run = asyncio.run(_run(fx_env, sid))
    assert run["status"] == "do_not_send"
    assert {"ROLE_CHANGE_DETECTED", "EXCLUDED_ACCOUNT"} <= flags(run)
    assert "research" not in run["state"]["stages"]  # stopped before any research spend


def test_ec1_rep_proceeds_with_own_input(tmp_env):
    db, orch, run_id, run = asyncio.run(_run(tmp_env, "ambiguous_identity"))
    run = _resume(db, orch, run_id, run["resume_index"], resolution_choice="use_input")
    assert run["status"] == "awaiting_review", run["error"]
    assert "IDENTITY_UNVERIFIED" in flags(run)
    assert run["state"]["target"]["company"] == "Atlas"


def test_ec1_second_candidate_gets_its_own_research(tmp_env):
    db, orch, run_id, run = asyncio.run(_run(tmp_env, "ambiguous_identity"))
    c2 = run["state"]["resolution"]["candidates"][1]
    run = _resume(db, orch, run_id, run["resume_index"], resolution_choice=c2)
    assert run["status"] == "awaiting_review", run["error"]
    assert run["state"]["target"]["company"] == "Atlas Home Goods"
    assert all("atlashome" in s["source_url"] for s in run["state"]["signals"])
    assert "Robotics" not in run["state"]["draft"]["body"]


def test_ec3_qa_blocks_leaked_layoff_mention(fx_env):
    def leak(r):
        r["draft"]["body"] = r["draft"]["body"].replace("Hi Tom,", "Hi Tom, sorry about the layoffs.")

    sid = _variant(fx_env, "04_sensitive_signal.json", "Leaky Draft", leak)
    _, _, _, run = asyncio.run(_run(fx_env, sid))
    qa = run["state"]["qa"]
    assert not qa["passed"] and qa["revisions"] == 1  # one auto-revision, then surfaced to the rep
    assert "QA_FAILED" in flags(run)
    assert run["status"] == "awaiting_review"  # never silently shipped, never silently dropped


def test_ec3_qa_blocks_leak_of_llm_judged_avoid_signal(fx_env):
    """`avoid` can come from the LLM judge on an ordinary signal type, not just layoffs/legal/breach."""

    def judged_avoid(r):
        r["research"]["signals"][3]["summary"] = "Halcyon's CEO stepped down amid a board investigation."
        r["score"]["judgements"][3]["sensitivity"] = "avoid"
        r["draft"]["body"] = r["draft"]["body"].replace("Hi Tom,", "Hi Tom, with the CEO stepping down,")

    sid = _variant(fx_env, "04_sensitive_signal.json", "Judged Avoid", judged_avoid)
    _, _, _, run = asyncio.run(_run(fx_env, sid))
    check = next(c for c in run["state"]["qa"]["checks"] if c["name"] == "sensitive_topics_avoided")
    assert not check["passed"] and "stepping down" in check["detail"]


def test_regenerate_with_alternative_hook_rewrites_draft(tmp_env):
    db, orch, run_id, run = asyncio.run(_run(tmp_env, "happy_path"))
    run = _resume(db, orch, run_id, STAGE_INDEX["hook"], forced_hook_index=0)
    assert run["status"] == "awaiting_review", run["error"]
    assert run["state"]["hook_choice"]["primary"]["signal_ids"] == ["s2"]
    assert "Series C" in run["state"]["draft"]["body"]
    assert run["state"]["qa"]["passed"]


def test_stage_exception_fails_run_visibly(tmp_env):
    """Invariant: stages never swallow exceptions; the run goes to `failed` with the reason."""
    db, orch = DB(tmp_env.db_path), None
    orch = Orchestrator(db, EventBus(), tmp_env)
    run_id = db.create_run({"full_name": "Nobody Known", "company": "Nowhere"}, "fake")
    asyncio.run(orch.execute(run_id))
    run = db.get_run(run_id)
    assert run["status"] == "failed" and "MissingFixture" in run["error"]


# ------------------------------------------------------------------ guards found by live runs (D14)
def test_ec2_move_to_board_seat_is_not_a_buyer(fx_env):
    def to_board(r):
        r["resolve"]["role_change"].update(current_company="Quanta Data", current_title="Board Member")

    sid = _variant(fx_env, "03_role_change.json", "Board Mover", to_board)
    _, _, _, run = asyncio.run(_run(fx_env, sid))
    assert run["status"] == "do_not_send"
    assert {"ROLE_CHANGE_DETECTED", "NOT_A_BUYER"} <= flags(run)
    assert "research" not in run["state"]["stages"]


def test_ec2_recent_joiner_at_listed_company_is_not_a_role_change(fx_env):
    """Model reports their *previous* move into the company the rep already has: the list is current."""

    def joined_listed(r):
        r["resolve"]["role_change"].update(previous_company="Old Co", current_company="Brightwave Foods")
        for c in r["resolve"]["candidates"]:
            c["company"] = "Brightwave Foods"

    sid = _variant(fx_env, "03_role_change.json", "Recent Joiner", joined_listed)
    _, _, _, run = asyncio.run(_run(fx_env, sid))
    assert "ROLE_CHANGE_DETECTED" not in flags(run)
    assert run["state"]["target"]["company"] == "Brightwave Foods"
    assert run["state"]["previous_role"]["previous_company"] == "Old Co"


def test_ec1_unverifiable_person_with_bare_company_name_pauses(fx_env):
    def not_found(r):
        r["resolve"].update(status="not_found", candidates=[], role_change=None)

    sid = _variant(fx_env, "02_ambiguous_identity.json", "Nobody Public", not_found)
    db, orch, run_id, run = asyncio.run(_run(fx_env, sid))
    assert run["status"] == "needs_input" and "IDENTITY_UNVERIFIED" in flags(run)
    assert "research" not in run["state"]["stages"]
    run = _resume(db, orch, run_id, run["resume_index"], resolution_choice="use_input")
    assert run["status"] == "awaiting_review", run["error"]


def test_unverifiable_person_with_company_domain_proceeds(fx_env):
    def not_found(r):
        r["resolve"].update(status="not_found", candidates=[], role_change=None)

    sid = _variant(fx_env, "02_ambiguous_identity.json", "Anchored Person", not_found)
    sc = next(s for s in load_scenarios() if s["id"] == sid)
    db, bus = DB(fx_env.db_path), EventBus()
    orch = Orchestrator(db, bus, fx_env)
    run_id = db.create_run({**sc["prospect"], "company_domain": "atlasrobotics.example"}, "fake")
    asyncio.run(orch.execute(run_id))
    run = db.get_run(run_id)
    assert run["status"] == "awaiting_review", run["error"]
    assert "IDENTITY_UNVERIFIED" in flags(run)


def test_one_paragraph_draft_is_sent_back_for_revision(fx_env):
    def blob(r):
        r["draft"]["body"] = " ".join(r["draft"]["body"].split())  # live Gemini once returned this

    sid = _variant(fx_env, "01_happy_path.json", "Blob Draft", blob)
    _, _, _, run = asyncio.run(_run(fx_env, sid))
    qa = run["state"]["qa"]
    fmt = next(c for c in qa["checks"] if c["name"] == "formatting")
    assert not fmt["passed"] and qa["revisions"] == 1 and "QA_FAILED" in flags(run)


def test_ec1_same_name_different_job_pauses(fx_env):
    """Live finding: a single confident match whose job doesn't fit the rep's title is a different person."""

    def lawyer(r):
        c = r["resolve"]["candidates"][0]
        c.update(title="Senior Attorney", company="Schwartz Atlas LLP", confidence=0.8)
        r["resolve"].update(status="resolved", candidates=[c])

    sid = _variant(fx_env, "02_ambiguous_identity.json", "Same Name Lawyer", lawyer)
    _, _, _, run = asyncio.run(_run(fx_env, sid))
    assert run["status"] == "needs_input"
    msg = next(f["message"] for f in run["state"]["flags"] if f["code"] == "IDENTITY_AMBIGUOUS")
    assert "Senior Attorney" in msg and "research" not in run["state"]["stages"]


def test_irrelevant_signals_are_not_usable_but_sensitive_ones_still_flag(fx_env):
    def low_relevance(r):
        for j in r["score"]["judgements"]:
            j["relevance"] = 0.1  # every signal, including the layoffs one, judged irrelevant to our offer

    sid = _variant(fx_env, "04_sensitive_signal.json", "Irrelevant All", low_relevance)
    _, _, _, run = asyncio.run(_run(fx_env, sid))
    sigs = {s["type"]: s for s in run["state"]["scored_signals"]}
    assert sigs["layoffs"]["exclusion_reason"].startswith("Sensitive")  # sensitivity wins, rep is warned
    assert sigs["hiring"]["exclusion_reason"] == "Not relevant to what we sell"
    assert {"SENSITIVE_SIGNAL_SUPPRESSED"} <= flags(run)


def test_ec2_announced_move_is_worded_as_upcoming(fx_env):
    """Live regression (Max Chan, 2026-12-01): a move announced for January was reported as already done."""

    def announced(r):
        r["resolve"]["role_change"]["started"] = "2027-01"

    sid = _variant(fx_env, "03_role_change.json", "Announced Mover", announced)
    _, _, _, run = asyncio.run(_run(fx_env, sid))
    assert run["status"] == "awaiting_review", run["error"]
    msg = next(f["message"] for f in run["state"]["flags"] if f["code"] == "ROLE_CHANGE_DETECTED")
    assert msg.startswith("Moving from") and "starts 2027-01" in msg
    assert "joining Copperleaf Health" in run["state"]["stages"]["resolve"]["summary"]
