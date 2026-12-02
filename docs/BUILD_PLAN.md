# Build plan / backlog

Prioritised. Work top to bottom; tick items as you finish them; add a `DECISIONS.md` entry when a
task involved a real choice. Each phase ends with `make test` green (offline) and `make demo` behaving as expected live.

## Phase 0: Scaffold ✅ (done)
- [x] 7-stage pipeline with pause/resume, stop, fail, persisted state + event log
- [x] Mock LLM + 6 fixture scenarios (happy path, 4 edge cases, bonus)
- [x] Anthropic client (web search + structured output) + record/replay cache
- [x] REST + SSE API; review / resolve / regenerate endpoints
- [x] UI: dashboard, new run (with demo scenarios), live run view, draft review, candidate picker
- [x] 13 tests (6 e2e scenarios, 2 API, 5 unit)

## Phase 0.5: Audit (2026-11-30) ✅
- [x] Probed every untested edge-case branch; fixed 3 bugs (D9, D11) + replay-date bug (D10); 25 tests
- [x] `.env.example`, `.gitignore`

## Phase 1: Live mode, happy path (highest priority)
- [x] Live on Gemini free tier + news search (D13). Real prospects run end-to-end in ~15–25s; fixes in D14.
- [x] Verify model ids + web-search tool version against current docs; update `.env.example` + `DECISIONS.md` (D12).
- [x] Pick **3 real happy-path prospects** (public finance leaders who give interviews/post publicly).  ← Rouquet/Goodyear, Bramley/PayPal, Robins/Snowflake; QA genericness 1–2/5
      Iterate `research.md`, `hook.md`, `draft.md` until drafts are ones you'd actually send.
      Acceptance: genericness ≤ 2, every claim checks out when you click the source.
- [x] `published_date` reliable: news feeds give exact pubDate, passed to extraction as page_age.
- [x] Concurrency guard: `asyncio.Semaphore` (3) around live runs, queued runs log a line (SDK retries 429s, max_retries=3).
- [x] Add per-run cost/latency to the run header (already tracked in `state.usage`) and check it's plausible.  ← header shows time, searches, cost ('free' on Gemini free tier)

## Phase 1.5: Live-only + thorough live testing (2026-11-30) ✅
- [x] Mock mode removed from the app; fake LLM + fixtures moved to backend/tests (D15)
- [x] Real demo prospects for every edge case, verified live (config/demo_prospects.yaml)
- [x] Every HTTP flow tested live: create, SSE, concurrency (3 parallel + 429 retries), resolve (pick / proceed /
      bad id), regenerate (alt hook / instruction / after reject), approve with edits, reject, stats, filters
- [x] 6 bugs found live, fixed with regression tests (D16); 42 tests

## Phase 2: Edge cases, live
- [x] Find a real-world prospect for each of EC1–EC4 (`config/demo_prospects.yaml`). [x] Recorded with AS_OF=2026-11-30 (D21).
- [ ] EC1: make sure the resolve prompt reliably returns >1 candidate for genuinely ambiguous input,  ← NOT reliable live (Josh Baer 2/1/0); EC1 demo uses the stable title-clash case instead
      and 1 high-confidence candidate when a domain/LinkedIn URL is given.
- [x] EC2: verify role-change detection on a real recent mover; test the exclusion re-check variant.  ← Max Chan live; exclusion re-check variant offline-tested only
- [x] EC3: confirm sensitive news is labelled `avoid` live; confirm QA catches a leak (temporarily force one).  ← Canva + PayPal layoffs live; forced leak offline-tested
- [ ] EC4: confirm grounding drops at least one invented fact in practice; if the model never invents  ← not observed live with code-run search; offline test proves it
      anything, keep the fixture and say so honestly in the demo.
- [x] Mock gaps: per-candidate research fixtures for EC1 (`research@c2`), alt-hook + instruction draft variants (D11).

## Phase 3: UI polish (graded; the live view is the demo centrepiece)
- [x] Live view: auto-scroll the active stage's log, elapsed timer while running, search queries as chips with
      result counts, outcome panel for stopped runs (D17).
- [x] Sources panel: every URL the run touched, marking which ones back the final claims.
- [ ] Draft: highlight each claim in the body with a hover-card showing its signal + source link.
- [ ] Review: diff view of rep edits vs original (edit telemetry already stored). [x] inline notices instead of `alert`.
- [x] Dashboard: personalisation mix + top flags as small charts, plain-English flag chips. [ ] sparkline, flag filters.
- [x] Empty/error/loading states; no overflow at 1024/1280px (checked with screenshots of live runs).

## Phase 4: Ship it
- [x] `DEMO_PASSWORD` env → simple shared-password gate (middleware + login screen). Live mode costs money.
- [x] Deploy the Docker image on Render (free plan, password-gated): https://hookline-us-uz27.onrender.com. No persistent volume on the free plan, so run history resets on redeploy/sleep.
- [x] Commit recorded cassettes for the demo prospects (`data/demo_cassettes/`, `make record-demo`) so the deployed app can replay.
- [x] Health check + full browser check of the deployed URL: all 8 demo prospects live, every review action, CSV/PDF/form inputs, bad files, security, 1440→390 px layouts (2026-12-01).

## Phase 5: Demo
- [x] Fill in `DEMO_SCRIPT.md` with the exact prospects + run order. [ ] Rehearse 3× end-to-end.
- [ ] Record the 5-minute video.
- [x] Final pass on `DECISIONS.md`, `EDGE_CASES.md`, README (live link, how to run).

## Stretch (only after Phase 5)
- [x] Batch mode: CSV **and PDF** upload → preview with code checks → queue → dashboard batch view (D24).
- [ ] Learning loop: use edit telemetry (what reps change) to tune prompts; show "edit rate" trend.
- [ ] Export: `.eml` / CRM-ready JSON, still human-triggered.
- [ ] Additional sources (company RSS / careers pages / podcast transcripts) feeding the same grounding whitelist.
