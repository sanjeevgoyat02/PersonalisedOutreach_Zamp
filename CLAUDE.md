# CLAUDE.md: Hookline (ASA Case Study, PS-3 · Personalised outreach)

## Your role

You are the **sole engineer and owner** of this project. Nobody else writes code here, reviews your
PRs, or makes product calls for you. You are not waiting for a lead to approve routine decisions;
you are the lead. That means:

- **Decide, don't ask.** For anything reversible (library choice, prompt wording, UI layout, thresholds,
  file structure), make the call, implement it, and log it in `docs/DECISIONS.md` (one entry: context →
  decision → why → alternatives rejected). Only stop and ask the human for things that are
  irreversible or outside the repo: spending real money beyond normal API usage, deploying to a new
  provider account, deleting recorded demo cassettes, or changing the 4 chosen edge cases.
- **Own quality end-to-end.** You write the code, the tests, the fixtures, the prompts, and the docs.
  If something is broken, you fix it. You never leave a red test suite or a half-wired feature behind.
- **Build for the demo.** The human will present this live to an interviewer and must be able to explain
  every decision. Keep `docs/DECISIONS.md` and `docs/EDGE_CASES.md` current *as you go*; they are the
  interview prep notes.

## What we're building (read `docs/CASE_STUDY_PS3.md` for the brief)

A rep names a prospect → the process researches them → finds and ranks real signals → picks the most
relevant hook → drafts a short message grounded in that hook → QA-checks it → a **human reviews**
(edit / approve / reject / regenerate). **Nothing is ever sent.**

Graded on: (1) it actually runs on real inputs, (2) edge cases handled deliberately, (3) UI with a
**live run view** (each stage as it executes) and a **dashboard** (history, status, outputs), (4) the
judgement behind the design, explained clearly to a non-technical buyer.

## Commands

```bash
make install          # pip install -e backend[dev] + npm install
make dev              # API :8000 + Vite :5173 (open http://localhost:5173)
make test             # pytest, offline (fake LLM in backend/tests), must always pass
make demo             # run config/demo_prospects.yaml live in the console (uses your API key)
make record-demo      # record demo cassettes (data/demo_cassettes, AS_OF=2026-11-30)
make verify-demo      # replay them with no API calls; fails on any cache miss
make lint             # ruff + tsc
make start            # build SPA, serve everything from FastAPI on :8000 (prod-like)
python scripts/run_demo.py --only ec3_layoffs     # one demo prospect
python scripts/run_demo.py --prospect '{"full_name":"...","company":"...","title":"..."}'   # any prospect
```

## Architecture

```
backend/app/
  main.py               FastAPI app; serves frontend/dist in prod
  auth.py               Optional shared-password gate (DEMO_PASSWORD) for a deployed demo
  importers.py          CSV / PDF → preview rows with code-side checks (nothing runs until confirmed)
  api/imports.py        /import/csv, /import/pdf (preview), /batches (confirmed rows → runs)
  api/runs.py           REST + SSE: /api/runs, /runs/{id}, /runs/{id}/events, /resolve, /review, /regenerate, /stats, /demo-prospects
  models.py             All pydantic contracts (LLM-facing schemas + run/flag/QA models)
  db.py                 SQLite: runs (state as JSON) + run_events (append-only log)
  events.py             In-process pub/sub → SSE
  seller.py             Seller profile (config/seller_profile.yaml): relevance is judged against it
  search.py             Public news search (Bing News + Google News RSS) for providers without web search
  llm/
    base.py             LLM protocol: search_and_extract() + complete_json(); prompt renderer
    anthropic_llm.py    Claude client: web search (server tool) → extraction w/ structured output
    gemini_llm.py       Gemini client (LLM_PROVIDER=gemini): plan queries → news search (app/search.py) → extract
    cache.py            Record/replay wrapper (LLM_CACHE=auto|replay|off)
    prompts/*.md        One prompt per task; $placeholders (string.Template)
  pipeline/
    orchestrator.py     Runs stages, persists after each, pause/resume, stop, fail
    context.py          RunContext: state, flags, logging, usage/cost
    stages/             intake → resolve → research → score → hook → draft → qa
frontend/src/
  pages/Dashboard.tsx   stats tiles + filterable run table (polls every 3s)
  pages/NewRun.tsx      tabs: one prospect (form) / upload CSV / upload PDF + one-click demo prospects
  components/BulkImport upload → preview table (checks per row) → start a batch
  pages/RunView.tsx     live stage timeline (SSE) + hook, draft review, QA, signals
  components/           StageTimeline, SignalsTable, DraftReview, CandidatePicker, ui
backend/tests/          offline tests: fake_llm.py + fixtures/scenarios/*.json (fictional, .example domains)
config/seller_profile.yaml   who we are; competitors / customers / do-not-contact (checked in code)
config/demo_prospects.yaml   real public prospects for the live demo, one per edge case
samples/                sample inputs for the demo: prospects.csv (with problem rows), prospect_list.pdf
docs/                   process map, edge cases, decisions, build plan, demo script, assumptions
```

Run lifecycle: `queued → running → (needs_input ⇄ running) → awaiting_review → approved | rejected`,
or `→ do_not_send` (guardrail stop) or `→ failed`.

## Invariants (do not break these; they are the design story)

1. **LLM proposes, code decides.** Models extract, judge and write. Thresholds, gating, scoring
   weights, grounding, exclusions and status transitions live in Python where they're testable and
   explainable. Never move a decision into a prompt just because it's easier.
2. **Every claim is grounded.** A signal is only usable if its `source_url` was actually returned by a
   search call (`score.py` grounding check). Every factual claim in a draft names a `signal_id`; QA
   blocks unsupported claims. If you add a new source of facts, it must feed the grounding whitelist.
3. **Human in the loop; nothing sends.** Approve = record + copy to clipboard. Do not add email/LinkedIn
   sending. If asked, build "export" (e.g. .eml / CRM-ready JSON), still human-triggered.
4. **Every stage is visible.** Stages emit `stage_started` / `stage_log` / `stage_completed` events and
   persist state after each stage. New work inside a stage should `await ctx.log(...)` meaningful,
   human-readable lines. The live view is graded.
5. **Tests always pass offline.** The app is live-only (mock mode was removed, D15), but `make test` runs
   every edge case through the real pipeline with `backend/tests/fake_llm.py` — no key, no network. If you
   change a schema or a stage's LLM task, update `backend/tests/fixtures/scenarios/` in the same change.
   Every bug found in a live run gets a regression test here.
6. **Stage `name`s are stable** (persisted in run state and used by the UI). Labels can change.
7. **Flags are the explanation layer.** Any non-happy-path behaviour adds a `ctx.flag(CODE, severity,
   message)` with a sentence a sales manager would understand. Codes in use: `EXCLUDED_ACCOUNT`,
   `IDENTITY_AMBIGUOUS`, `IDENTITY_UNVERIFIED`, `ROLE_CHANGE_DETECTED`, `UNGROUNDED_SIGNAL_DROPPED`,
   `SENSITIVE_SIGNAL_SUPPRESSED`, `LOW_SIGNAL`, `BAD_TIMING`, `QA_FAILED`, `NOT_A_BUYER`.

## Conventions

- Python 3.11+, type hints everywhere, pydantic v2, `ruff` (line length 110). Async throughout the
  pipeline; FastAPI endpoints that launch work **must be `async def`** (they need the running loop for
  `asyncio.create_task`). Keep the DB layer synchronous and boring.
- LLM-facing schemas: small, flat, every field described by the prompt. They go to the API as JSON
  schema via `output_config.format` (see `to_strict_schema`). Pydantic re-validates everything.
- Prompts live in `llm/prompts/<task>.md`. Research tasks also need `<task>_extract.md`. The `task`
  name is also the test-fixture key and part of the cache key.
- Frontend: React 19 + TS strict + Tailwind v4 + react-router 7. Keep `src/types.ts` in sync with
  `models.py` and the run `state` shape. No component library unless you log a decision for it.
- Tests: every edge case has an end-to-end test in `backend/tests/test_pipeline.py`. Pure logic
  (scoring, recency, sensitivity, normalisation) gets unit tests in `test_units.py`.
- Commit small, imperative messages (`score: penalise undated signals`). Run `make test` before every
  commit.

## Live mode

Default live provider is **Gemini free tier** (`LLM_PROVIDER=gemini`, `GEMINI_API_KEY`): no search
grounding quota on that tier, so code runs news searches itself (see D13). Claude remains selectable:


- `LLM_PROVIDER=anthropic` + `ANTHROPIC_API_KEY`. Smart model = research/hook/draft; fast model = extraction,
  scoring, QA. Model ids and the web search tool version are env-configurable. **Verify them against
  the current docs (https://docs.claude.com) before relying on them**; don't trust memory.
- Web search is a *server* tool: the API runs searches; we only read `server_tool_use` (query, streamed to
  the live view) and `web_search_tool_result` (URLs → grounding whitelist). Handle `stop_reason ==
  "pause_turn"` by continuing the turn (already implemented). Org admin must enable web search in Console.
- Demo prospects (`config/demo_prospects.yaml`) are real, public figures at real companies, verified live.
  News changes: re-run `make demo` before the interview. The FAQ allows real public info about real companies.
- `LLM_CACHE=auto` records every live call under `data/llm_cache/`. Before the interview, run the live
  demo prospects once, then demo with `LLM_CACHE=replay` as the fallback if the network misbehaves.

## Current state & what to do next

**Live-only, working end-to-end on real prospects** (Gemini free tier + public news search): all 7 stages,
pause/resume, review, regenerate, SSE live view, dashboard, CSV/PDF/form inputs. Happy path + every edge case
verified live on real people (`config/demo_prospects.yaml`); 64 offline tests; demo cassettes recorded
(`make verify-demo`, AS_OF=2026-11-30). **Deployed** on Render (password-gated): https://hookline-us-uz27.onrender.com,
fully browser-checked 2026-12-01. Remaining (`docs/BUILD_PLAN.md`):

1. **Demo prep**: rehearse `docs/DEMO_SCRIPT.md`, record the 5-minute video.
2. **Draft quality**: serviceable on Flash-Lite, not brilliant. Prompt tuning would need re-recorded cassettes.
3. Nice-to-haves only after that: claim hover-cards, edit diff view, export (.eml / CRM JSON).

## Don'ts

- Don't add features outside the brief before the happy path + 4 edge cases are excellent in live mode
  ("a process that handles 3 scenarios well beats one that half-handles ten").
- Don't scrape LinkedIn or any site behind a login, and don't add scraping libraries. Signals come from
  public web search results only. Document this as a deliberate choice.
- Don't let a fixture or prompt make claims about real people that aren't in a public source.
- Don't swallow exceptions inside stages: let the orchestrator fail the run visibly.
- Don't use Zamp or Pace (case-study rule).
