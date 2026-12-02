# Decision log

Lightweight ADRs. Newest at the bottom. Format: **context → decision → why → rejected alternatives.**
Keep entries short: this is what gets explained in the interview.

---

### D1: Plain Python + FastAPI + React rather than n8n/Make/Zapier
- **Context:** Needs branching logic (pause/resume, fallbacks, grounding), a custom live view, and tests.
- **Decision:** FastAPI backend, React SPA, SQLite. Single container deploy.
- **Why:** Edge-case logic is the graded part; it's far easier to make deliberate, testable, and
  explainable in code. Custom UI is required anyway.
- **Rejected:** n8n (great for linear flows, awkward for human-in-the-loop resume and per-stage UI);
  Lovable-only (UI fast, logic opaque).

### D2: "LLM proposes, code decides"
- **Decision:** Models extract/judge/write; thresholds, scoring, gating, exclusions, status live in Python.
- **Why:** Explainability to a buyer ("why did it pick that hook?" has a numeric answer), testability,
  and stability across model changes.

### D3: Claude server-side web search as the only research source
- **Decision:** Use the Messages API web search tool; capture returned URLs as a grounding whitelist.
- **Why:** One vendor, no scraping, citations built in. Returned URLs give a cheap hallucination check.
- **Rejected:** LinkedIn scraping (ToS/legal + brittle), paid enrichment APIs (Apollo/Clearbit: cost,
  setup time; could be added later as another source feeding the same whitelist).

### D4: Two-call research (search → extract)
- **Decision:** Research call (smart model + web search, free text) then extraction call (fast model,
  structured output).
- **Why:** Searching and strict JSON formatting compete in one call; splitting is more reliable and the
  extraction is cheap.

### D5: Pause for identity ambiguity instead of guessing
- **Decision:** `needs_input` state + resume from the same stage.
- **Why:** Writing to the wrong person is the worst failure; one click from the rep is cheap.

### D6: Score weights and 90-day recency half-life
- **Decision:** relevance .35, specificity .25, recency .20, credibility .10, person-level bonus .10.
- **Why:** Relevance to *our* offer matters most; specificity is what makes a message not-generic;
  recency matters but a 4-month-old podcast beats yesterday's generic press release.
- **Revisit:** after live runs on ~10 real prospects.

### D7: Mock mode + record/replay cache  *(mock mode superseded by D15; the replay cache stays)*
- **Decision:** Fixture-backed mock LLM; live calls cached by prompt hash; `LLM_CACHE=replay` for demos.
- **Why:** Deterministic tests, development without spend, and a demo that can't be killed by a flaky network.

### D8: Nothing sends
- **Decision:** Approve = persist + copy to clipboard.
- **Why:** The brief requires human-in-the-loop. Sending adds deliverability/compliance scope with no grading upside.

### D9: Sensitive-topic QA covers *every* `avoid` signal, and the QA judge sees the do-not-mention list
- **Context:** Audit found that if the LLM judge marked an ordinary signal (e.g. `press`: "CEO stepped down
  amid investigation") as `avoid`, the deterministic leak check had no terms for that type and passed a
  draft that mentioned it. The LLM QA judge was never told what was held back.
- **Decision:** `avoid` signals of known types use their own term list; any other type is checked against
  the full sensitive vocabulary (incl. "stepping down", "tough time"). The QA prompt now gets the held-back
  topics and returns `sensitive_mentions` (blocking), so indirect allusions are caught too.
- **Why:** EC3's promise is "the draft never touches the bad news", wherever the `avoid` label came from.
- **Rejected:** Forcing every `avoid` into a fixed type (loses the judge's nuance).

### D10: Every run has a pinned "as of" date (`AS_OF` env / run state)
- **Context:** Research prompts embed today's date and recency scores feed later prompts, so the
  record/replay cache key changed daily: cassettes recorded before the interview would all miss on the day.
- **Decision:** A run stores `as_of` in its state on first execution (`AS_OF` env overrides). Record and
  replay demo prospects with the same `AS_OF`.
- **Why:** Makes the replay fallback actually work, and a paused run resumed tomorrow keeps consistent scoring.

### D11: Test fixtures have per-branch variants (`task@c2`, `task@hook:s2`, `task@instruction`)
- **Context:** Picking the 2nd candidate in EC1 produced a draft about the *1st* candidate's company, and
  "use alternative hook" / "regenerate shorter" returned the identical draft in mock mode.
- **Decision:** The mock looks up the most specific key first (picked candidate → chosen hook / rep instruction
  → plain task). Added fixtures for Atlas Home Goods, the Series C hook, and a shortened draft.
- **Why:** The interviewer may click any branch in the demo; every human-in-the-loop path must behave.

### D12: Live client tuned for current models
- **Decision:** `web_search_20260209` (current tool version for Sonnet 5.5), `max_tokens` 16k (Sonnet 5.5 /
  Haiku 5.5 think adaptively, and thinking counts against `max_tokens`), explicit failure on `refusal` /
  `max_tokens` stop reasons (instead of a confusing JSON parse error), per-model pricing for the cost column,
  and a semaphore (`MAX_CONCURRENT_LIVE_RUNS`, default 3) so a burst of live runs queues visibly.
- **Why:** Verified against current API docs; none of this had been exercised live yet.

### D13: Gemini free tier as the live provider, with code-run news search
- **Context:** The available key is a Gemini free-tier key. Probed on 2026-11-30: plain/JSON generation
  works on `gemini-3.5-flash-lite` (~1.5s); **Google Search grounding returns 429 on every model** (no free
  quota); Pro models 429; `gemini-3.8-flash` hangs; `gemini-3.5-flash` ~22s per call; Gemini 2.5 is closed to
  new keys.
- **Decision:** `LLM_PROVIDER=gemini`. Research becomes plan → search → extract: Gemini proposes queries,
  *our code* runs them against public news RSS search (Bing News + Google News; keyless, machine-readable,
  no scraping), Gemini extracts structured signals from the results. Both tiers default to
  `gemini-3.5-flash-lite`; the client retries 429/503 with backoff (shown in the live view) and falls back
  to the other configured model. The Claude client stays selectable (`LLM_PROVIDER=anthropic`).
- **Why:** Keeps invariant 2 intact and arguably stronger: the grounding whitelist is exactly the URLs our
  code fetched, the model can't "find" a source. Feeds give exact publish dates (recency scoring is reliable)
  and snippets (evidence quotes). Zero cost.
- **Trade-offs (say these in the interview):** news-only search misses LinkedIn posts, podcasts and team
  pages, so person-level signals and identity checks are weaker than with full web search; Google News links
  are redirect URLs. Flash-Lite drafts are serviceable, not brilliant. Upgrade path: paid Gemini (grounding)
  or Claude, no pipeline changes.
- **Rejected:** scraping search result pages (ToS, brittle, banned by our own rules); asking the model to
  "remember" facts without search (ungrounded, would all be dropped by the grounding check anyway).

### D14: Guards added after the first live runs
- **Joined the listed company recently ≠ job change.** The model reported Brian Robins' 2025 move *into*
  Snowflake as a role change. Code now ignores a role change whose new company is the one on the list
  (kept as `previous_role` context).
- **Moved into a non-operating role → `do_not_send` (`NOT_A_BUYER`).** Mike Scarpelli left the Snowflake CFO
  seat; his current role is a ClickHouse board seat, and the pipeline had retargeted and pitched AP
  automation to a board member. Board/advisor/investor/retired/chair titles now stop the run with "find who
  replaced them".
- **Unverifiable person + bare company name → pause.** "David Lee, Atlas" matched nothing; the run carried on
  and research picked an unrelated "Atlas-SSI", writing a confident draft about the wrong company — the
  exact failure EC1 exists to prevent. Now: no public match and no website/LinkedIn → `needs_input`; with a
  domain or LinkedIn it proceeds, flagged `IDENTITY_UNVERIFIED`.
- **Draft polish:** signature is appended by code if the model drops it; a 3/5 genericness score triggers the
  one automatic revision (still a warning if it stays at 3); the draft prompt demands the concrete detail
  from the signal instead of a vague reference.

### D15: Live-only app; the fake LLM lives in the tests
- **Context:** Owner's call: the app should only ever do real research. Mock mode (fictional prospects,
  canned responses, a mock/live toggle) made the demo look staged.
- **Decision:** Removed mock mode from the app: `LLM_MODE`, the mock client, the fixture loader, the toggle and
  the fictional one-click scenarios. The one-click panel now runs **real, public demo prospects**
  (`config/demo_prospects.yaml`), one per edge case, all verified live. The fictional fixtures and a fake
  LLM moved to `backend/tests/`, used only by `make test`.
- **Why keep a fake in the tests:** without it, every test needs a key, spends quota, gives different
  answers each run, and fails in CI. The tests prove the *pipeline's* logic (gating, grounding, pausing,
  QA), which doesn't depend on what the model says.
- **Demo fallback:** the record/replay cache (`LLM_CACHE=replay` + fixed `AS_OF`) replays real recorded runs
  if the network fails mid-interview — real data, not fixtures.

### D16: More guards from testing the live app thoroughly (2026-11-30)
Each was a real failure on a real prospect, now fixed in code with a regression test:
- **Sensitive-headline safety net (EC3).** Canva's 22% layoffs were in the search results but the extraction
  model skipped them. Code now scans every fetched headline that names the company for layoff / legal /
  breach terms and adds any the model missed, so they're always held back and flagged.
- **Seed queries.** Code always runs `"Name" Company` and `Company` (latest news) on top of the model's plan;
  the model's plan had omitted "latest company news", which is where bad news shows up.
- **Same name, different job (EC1).** "David Kim, CFO, Atlas" resolved at 0.8 confidence to a Senior Attorney
  at a law firm called "...Atlas". Rep says finance title + best match isn't finance → pause.
- **Loose same-company match (EC2).** "Goodyear" vs "The Goodyear Tire & Rubber Company" was reported as a
  job change. Role-change checks now match on contained words (exclusion lists stay exact).
- **Placeholder proof points never reach the model.** A draft stated the profile's `[placeholder]` customer
  result as fact.
- **Formatting check.** Gemini once returned the draft as one paragraph with the signature inline; QA now
  blocks that and triggers the automatic revision.

### D17: UI pass + two more live fixes (2026-11-30)
- **UI:** plain-English flag and QA names (codes kept as tooltips), de-duplicated flag chips, a "Don't contact
  this prospect" outcome panel for stopped runs, live elapsed timer, search queries as chips with result
  counts, clickable sources with publisher domain, "Sources searched" panel (marks the ones in the draft),
  dashboard charts (personalisation mix, what the process caught), resolved titles, inline notices instead
  of `alert()`, no horizontal overflow at 1024/1280px. Checked by screenshots of real live runs.
- **Relevance floor:** signals the judge rates < 0.3 relevant to our offer are not usable (live: "local chef
  opens restaurants" was offered as a hook). Sensitivity is checked first so bad news is still flagged.
- **Whole-word company match in the sensitive-headline net:** "Canvas hack" was flagged as Canva news.
- **Demo prospects re-cast for stability:** Josh Baer's identity result varied 2/1/0 candidates across fresh
  runs; EC1 now uses David Kim (4/4 stable), Josh Baer moved to EC4.

### D18: Deploy readiness — password gate + .dockerignore
- **Password gate:** one shared `DEMO_PASSWORD`, an HMAC-signed httponly cookie, a tiny server-rendered login
  page; `/api/health` open for platform checks; off when unset. **Why:** a public link would let anyone
  start runs and exhaust the free Gemini quota, possibly mid-interview. **Rejected:** user accounts/OAuth
  (scope), basic-auth (EventSource can't send headers, and browsers' basic-auth UX is poor).
- **.dockerignore:** without it `COPY frontend/ ./` overwrote the Linux `node_modules` from `npm ci` with the
  Mac's native rollup/esbuild/tailwind binaries (the build would fail on any Linux host) and baked the local
  run database into the image.

### D19: Client-side rate limiting for the Gemini free tier
- **Context:** A clean-copy test launching all 8 demo prospects at once failed 2 runs with 429s: 3 parallel
  runs fire ~70 calls/min, and the free tier allows ~15 (measured: 17 calls OK, the 18th → 429 "retry in
  31s"). The old backoff (3/8/15 s, and it obeyed a "0s" retry hint) gave up before the minute window reset.
- **Decision:** a process-wide limiter (`GEMINI_RPM`, default 14) paces every Gemini call; waits are logged to
  the live view. 429 backoff is now 10/20/30 s and never shorter than Gemini's own hint. Stage timeout 300 s.
- **Why:** under load, "a bit slower" is acceptable in a demo; "failed" is not. **Rejected:** forcing 1 run at a
  time (wastes the budget when runs are paused waiting for a rep); paid tier (owner's call, not needed).

### D20: Clean-clone end-to-end test findings (2026-11-30)
Tested exactly the files git would commit, installed from scratch per the README, 8 demo prospects launched
at once from the UI, cache off. Found and fixed:
- **Queued run page crashed (blank page).** A run waiting for a slot had state `{}`; the run page read
  `stages`/`flags` from it. Runs are now created with the full state shape, and the UI tolerates missing
  fields. Verified in Chrome: a queued run renders, says it's waiting, and updates live to completion.
- **Rate limits** under a burst → D19.
- **EC3 can legitimately end as `do_not_send` (BAD_TIMING)** when the only usable recent news is the layoffs;
  the demo card now says either outcome is correct.
- First live **ungrounded-signal drop** observed (EC4, Josh Baer): the model cited a URL our code never fetched.

### D21: Curated demo recordings that replay like a live run
- **Decision:** `make record-demo` records every demo prospect plus the on-camera clicks ("proceed anyway" on
  both EC1 pauses; "shorter, less formal" and "different angle" on the happy path) into
  `data/demo_cassettes/`, pinned to `AS_OF=2026-11-30`. Recordings now include each stage's live-view log
  lines; replay re-emits them at `REPLAY_DELAY_MS` (300 ms), so the timeline fills in as it would live.
  `make verify-demo` replays everything with an invalid API key and fails on any cache miss.
- **Why:** the live demo is the graded centrepiece; Gemini's free tier can rate-limit or fail mid-interview.
  Replay is real recorded data (not fixtures), clearly labelled "(replaying recorded research…)".
- **Limits:** a regenerate instruction that wasn't recorded is a cache miss in replay mode; usage counters
  (searches) show 0 when replaying. Ad-hoc dev recordings (`data/llm_cache/`) are now git-ignored.

### D22: Deploy on Render (free), from a Blueprint
- **Decision:** `render.yaml` defines one Docker web service (free plan, Singapore region), health check
  `/api/health`, secrets (`GEMINI_API_KEY`, `DEMO_PASSWORD`) entered in the dashboard, auto-deploy on push.
  Uvicorn trusts proxy headers so the app sees HTTPS and sets a secure auth cookie.
- **Why:** zero cost, deploys straight from the private GitHub repo with the existing Dockerfile, no CLI needed.
- **Trade-offs:** free instances sleep after ~15 min idle (warm it up before the interview) and have no
  persistent disk (run history resets on redeploy; the demo recordings ship inside the image).
  **Rejected:** Railway (trial credit runs out), Fly.io (card + CLI).

### D23: Survive the free tier's daily quota and overloaded models
- **Context:** Deployed test: EC1 took 145 s. Measured cause: `gemini-3.5-flash-lite`'s **daily** free request
  quota was used up by a day of testing ("GenerateRequestsPerDayPerProjectPerModel-FreeTier", reset in ~18 h).
  Daily quotas are **per model**. Then the first fallback was overloaded (503) and the next timed out at 45 s
  on a ~50-source extraction, so a run failed.
- **Decision:** fallback chain `GEMINI_FALLBACK_MODELS` (default `gemini-3.1-flash-lite,gemini-3-flash-preview`,
  both verified to do structured output in ~3–4 s). A per-day 429 switches models immediately and marks the
  model exhausted until its reset; a 503 gets one quick retry, then the next model; a timeout (now 90 s) moves
  on; if the whole chain fails once, one more pass after 8 s. If every model's daily quota is gone, the error
  says when it resets and how to switch to the recorded demo runs.
- **Result:** with the main model exhausted, the happy path completed live in 37 s (was 5.5 min / failed).
- **Lesson for the demo:** don't burn the quota testing on interview day; warm up with 1–2 runs only.

### D24: Bulk inputs — CSV and PDF, preview before spend
- **Context:** The brief lists real inputs as "a PDF, a form submission, a CSV row, a prospect name". The form
  covered one prospect; an SDR's real starting point is a list (the brief's "list of 200").
- **Decision:** Upload a CSV (header aliases for CRM/event exports) or a PDF (prospect/attendee list, LinkedIn
  "Save to PDF"). Both produce a **preview**, never runs: code flags missing fields, in-file duplicates,
  excluded accounts and anyone researched in the last 7 days, and unticks them. Confirmed rows become a
  **batch** (max 25) — runs queue under the concurrency cap and rate pacing; the dashboard filters by batch.
  PDF: `pypdf` extracts text; the model proposes the people; **code only accepts a name whose words appear in
  the PDF text** (same "LLM proposes, code decides" rule as identity and grounding). Scanned PDFs without a
  text layer are rejected with a clear message.
- **Why:** shows the realistic workflow (list in → review inbox out) without spending quota on bad rows, and
  the "already researched" check covers the parked "duplicate prospect contacted this week" edge case.
- **Rejected:** OCR for scanned PDFs (heavy dependency, low value); auto-running uploads without a preview.

### D25: Cool down misbehaving models
- **Context:** `gemini-3-flash-preview` answered tiny prompts in 3 s but hung for the full timeout on real ones,
  repeatedly; a PDF import took 4.5 min while the primary model's daily quota was exhausted.
- **Decision:** a model that times out or stays overloaded is tried *last* for 120 s; request timeout 60 s;
  fallback order `3.1-flash-lite → 3.1-flash-lite-preview → 3-flash-preview` (slowest last).

### D26: Security fix — SPA catch-all served files outside the UI folder
- **Found** while checking the deployed site: the route that serves the React app joined the URL path onto
  `frontend/dist` without checking the result stayed inside it, so URL-encoded `../` (e.g. `/..%2F..%2Fconfig/…`)
  returned arbitrary files: config, the run database, and on Linux `/proc/self/environ` (API key, demo password).
  Only reachable after the password gate, but anyone given the password could have read the key.
- **Fix:** resolve the path and serve it only if it is inside `frontend/dist`; everything else gets `index.html`.
  Unknown `/api/*` paths now return a JSON 404 instead of the SPA (they used to look like a 200 HTML page,
  which also fooled a deploy-version check). Regression test: `test_spa_route_cannot_read_files_outside_the_built_ui`.

### D27: Announced job moves are worded as upcoming; signals table on phones
- **Found** in the full deployed check (2026-12-01): live sources report moves *before* they happen
  (Max Chan → Suncor CFO "effective 2027-01-04"; Jerome Rouquet → Goodyear CFO "effective 2026-12-01"), but
  the flag said "Moved from Enbridge to Suncor", which tells a rep something that isn't true yet.
- **Decision:** code compares the start date to the run's date (`is_future`, ISO dates only, never guesses
  from free text). An announced move reads "Moving from Enbridge to Suncor Energy (starts 2027-01-04)" and the
  stage summary says "joining … on …". Retargeting is unchanged: the new role is still the hook and the
  stale CRM row is still flagged. Regression test: `test_ec2_announced_move_is_worded_as_upcoming`.
- **Also:** the signals table's fixed columns overlapped at phone width (390 px); it now keeps a minimum
  width and scrolls sideways inside its card, and the page itself never scrolls sideways.
- **Rejected:** stopping or pausing announced moves. The person has accepted the role and the announcement
  is the freshest, most relevant signal, so it's a reason to write, not to hold back.

### D28: Deploy from a US region and keep the instance awake
- **Found** (2026-12-03): every run on the deployed site failed at `resolve` with Gemini
  `HTTP 400: User location is not supported for the API use`. The same run worked from a laptop, and every
  fallback model gave the same refusal, so retrying can't help: Google stopped serving the free-tier API to the
  Singapore Render instance's network. The site had worked from there on 2026-12-01.
- **Decision:** `render.yaml` now deploys `hookline-us` in **Oregon** (US, a supported Gemini region). Render
  can't move a service between regions, so it's a new service with a new URL and the Singapore one is deleted.
  A GitHub Actions cron (`.github/workflows/keepalive.yml`) pings `/api/health` every 10 min so the free
  instance never sleeps. That also keeps run history, since sleeping wipes the container's disk. The ping
  doesn't touch Gemini, so it uses no quota, and one always-on free service fits in the 750 free hours a month.
  The failure card now says a region refusal won't be fixed by retrying, instead of "a retry usually works".
- **Limits:** a redeploy (every push to main) still resets run history (no persistent disk on the free plan).
  GitHub can delay scheduled runs by a few minutes, and it pauses cron after 60 days without repo activity.
- **Rejected:** Claude as the deployed provider (real spend), a proxy in another region (one more moving
  part, and it gets around a provider's regional policy), and a paid always-on plan (costs money).
