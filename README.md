# Hookline

**Prospect in → grounded, personalised outreach draft out, with a human in the loop.**
ASA Case Study · PS-3 (GTM: personalised outreach).

A rep names a prospect. Hookline confirms who they are, researches public signals (news, interviews,
funding, hiring, leadership moves), verifies and ranks them, picks the single most relevant hook, drafts a
short message where every claim is tied to a source, quality-checks it, and hands it to the rep to edit and
approve. **Nothing is ever sent automatically.**

## Quickstart

```bash
cp .env.example .env          # then set GEMINI_API_KEY (free tier works) — or LLM_PROVIDER=anthropic + ANTHROPIC_API_KEY
make install
make dev                      # http://localhost:5173
make test                     # offline: no key, no network, deterministic
make demo                     # run the demo prospects live in the console
```

Prod-like single process: `make start` → http://localhost:8000. Docker: `make docker`.

**Live demo:** https://hookline-us.onrender.com (password shared separately; if Render gave the service a
suffixed URL, use that).

**Deploying (Render):** push to GitHub → Render → **New → Blueprint** → pick the repo (`render.yaml` is
picked up) → enter `GEMINI_API_KEY` and **`DEMO_PASSWORD`** (every run spends API quota, so the public URL is
gated; `/api/health` stays open for health checks) → Apply. The service runs in **Oregon**: Gemini refuses free-tier calls from Render's Singapore region (D28).
Free instances sleep after ~15 min idle; `.github/workflows/keepalive.yml` pings `/api/health` every 10 min, so
set the repo variable `HOOKLINE_URL` (Settings → Secrets and variables → Actions → Variables) to the site URL.
Run history lives in the container and resets on redeploy.
Fallback if Gemini/network misbehaves: set `CACHE_DIR=/app/data/demo_cassettes`, `LLM_CACHE=replay`,
`AS_OF=2026-11-30` in the dashboard to replay the recorded demo runs.

## Inputs

| Input | Where | What happens |
|---|---|---|
| **Form submission** (one prospect) | New prospect → *One prospect* | Name + company (+ title, website, LinkedIn URL, notes) → a live run |
| **CSV row(s)** (a lead list) | New prospect → *Upload CSV list* | Flexible headers (Name or First/Last, Company/Organization, Job Title, Website…) → preview → batch |
| **PDF** (prospect/attendee list, LinkedIn "Save to PDF") | New prospect → *Upload PDF* | Text extracted; AI lists the people; **code keeps only names that appear in the PDF** → preview → batch |
| **API** | `POST /api/runs`, `POST /api/batches` | Same pipeline, e.g. from a CRM or web form |

Every upload is a **preview first**: code checks each row before any research is spent — missing name/company,
duplicates in the file, competitors/customers (would be stopped at intake), and prospects already researched
in the last 7 days. Max 25 per batch. Try `samples/prospects.csv` and `samples/prospect_list.pdf`.

## How it works

7 stages, each visible live: **intake** (exclusion lists, before any spend) → **identity** (is this the right
person, still at that company?) → **research** (the model plans searches; our code runs them against public
news search; the model extracts signals) → **score** (code: grounding, recency, sensitivity, weights) →
**hook** → **draft** → **QA** (deterministic checks + an LLM judge, one automatic revision).

Design rule: **the LLM proposes, code decides.** Thresholds, gating, grounding and status live in Python.
A signal is only usable if its URL came back from a search our code ran.

## Edge cases (all verified on real, public prospects — see `config/demo_prospects.yaml`)

| Case | What happens |
|---|---|
| EC1 Same name, wrong person | Pauses for the rep: "David Kim, CFO, Atlas" only matches an attorney; "Michael Lee, Summit" matches nobody |
| EC2 Stale CRM / job change | Max Chan: Enbridge → Suncor CFO, retargeted + "update CRM"; Mike Scarpelli: now a board member → do not send |
| EC3 Freshest news is sensitive | Canva's 22% layoffs / PayPal's India layoffs held back; QA blocks any mention |
| EC4 Thin footprint | Honest role-level angle, flagged LOW_SIGNAL; invented sources are dropped by the grounding check |
| Bonus: competitor | Stopped at intake in milliseconds |

## What to look at

- **Live run view** (`/runs/:id`): each stage lights up as it runs, with streamed search queries, scores,
  flags and decisions.
- **Dashboard** (`/`): every run with status, hook, personalisation level, flags, time, approval/edit rates.
- **Demo prospects** (`/new`, right panel): happy path + each edge case, one click each, live.

## Docs
- [Process map](docs/PROCESS_MAP.md) · [Edge cases](docs/EDGE_CASES.md) · [Decisions](docs/DECISIONS.md)
- [Assumptions](docs/ASSUMPTIONS.md) · [Build plan](docs/BUILD_PLAN.md) · [Demo script](docs/DEMO_SCRIPT.md)
- [CLAUDE.md](CLAUDE.md): engineering guide (also read by Claude Code)
