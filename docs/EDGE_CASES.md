# Edge cases

Picked because each one is a way a real SDR tool **embarrasses the rep or wastes the send**, not a
malformed-input check. Each one is (a) verified live on real, public prospects (`config/demo_prospects.yaml`)
and (b) covered by offline end-to-end tests (`backend/tests/`, fictional people, fake LLM).

| Case | Live demo prospect | Live result (2026-11-30) |
|---|---|---|
| EC1 | David Kim, CFO, Atlas | Pauses: only match is a law-firm attorney (title clash) — 4/4 fresh runs |
| EC1 | Michael Lee, CFO, Summit | Pauses: nothing public matches, "Summit" alone too ambiguous |
| EC2 | Max Chan, EVP, Enbridge | Detects move to Suncor CFO, retargets, "update CRM" |
| EC2 | Mike Scarpelli, CFO, Snowflake | Now a ClickHouse board member → do not send, `NOT_A_BUYER` |
| EC3 | Kelly Steckelberg, CFO, Canva | 22% layoffs + a fine held back; draft opens on a safe signal |
| EC3 | Claire Bramley, CFO, PayPal | PayPal's India layoffs held back; person-level hook on her appointment |
| EC4 | Josh Baer, ACVB (+ website) | Only weak company news → `LOW_SIGNAL`, honest role-level angle |
| Bonus | Chen Amit, CEO, Tipalti | Competitor → stopped at intake, 0 ms, no spend |

**Honest caveat for the interview:** live identity resolution is non-deterministic. "Josh Baer" returned
2 candidates, then 1, then 0 across three fresh runs, so it was moved from EC1 to EC4 (with the company
website, it reliably resolves). The *code* paths are deterministic and covered by offline tests; for the live
demo, record cassettes and replay them.

The scenario descriptions below are the offline test versions (fictional people).

---

## EC1: Ambiguous identity (`02_ambiguous_identity.json`)

**Scenario.** Rep enters "Daniel Kim, Finance Director, Atlas". There are several Atlases and several
Daniel Kims in finance.

**Why it's realistic.** Lists come from events, scraped directories and CRM exports with company short
names. Common names + generic company names are everywhere.

**Naive behaviour.** Grab the first search hit and write a confident, personalised email to the wrong
person, the most damaging failure an outreach tool can have.

**Our behaviour.** Stage 2 lists every plausible candidate with evidence and confidence. Code pauses the
run (`needs_input`) if confidence < 0.70, the top two are within 0.15, or the model says ambiguous. The UI
shows a candidate picker; the rep chooses (or proceeds with their own details, flagged as unverified).
The run resumes from stage 2: nothing upstream is re-run, nothing is wasted.

**Where.** `stages/resolve.py`, `components/CandidatePicker.tsx`, `POST /api/runs/{id}/resolve`.

**Tested branches.** Pick c1 (Atlas Robotics) → person-level draft; pick c2 (Atlas Home Goods) → its *own*
research and a company-level draft; "use my input" → proceeds, flagged `IDENTITY_UNVERIFIED`.

**Live variant to prepare.** A real common name at a company name shared across industries.
**Live-verified (2026-11-30):** "David Lee, Finance Director, Atlas" → nothing public matched → paused for the
rep instead of researching a random Atlas (D14). Still need a live case that returns 2+ candidates.

---

## EC2: Stale CRM data / job change (`03_role_change.json`)

**Scenario.** List says "Maria Lopez, Controller, Brightwave Foods". She left two months ago and is now
VP Finance at Copperleaf Health.

**Why it's realistic.** B2B contact data decays ~2–3% a month; job changes are the #1 reason lists go stale.

**Naive behaviour.** Research Brightwave and write to her about her old company's problems, or worse,
email her old address.

**Our behaviour.** Resolve detects `role_change`, retargets research to the **new** company, flags
`ROLE_CHANGE_DETECTED` ("update the CRM"), and **re-runs exclusion checks** on the new employer (if she moved
to an existing customer, the run stops). The new role becomes the strongest hook (first-90-days mandate).

**Where.** `stages/resolve.py::_post_checks`. **Stop variant** (moved to existing customer Fernwood
Health → `do_not_send` before any research spend) is covered by `test_ec2_move_into_existing_customer_stops`.
**Announced, not started yet** (seen live: Max Chan's Suncor start date is 2027-01-04): code compares the
start date to today and words it as "Moving from … (starts …)" rather than "Moved", so the rep isn't told
something that hasn't happened (D27, `test_ec2_announced_move_is_worded_as_upcoming`).

**Live variant.** Someone with a public "excited to join X" announcement in the last ~3 months.
**Live-verified (2026-11-30):** "Mike Scarpelli, CFO, Snowflake" → detected he left (now on ClickHouse's board)
→ `do_not_send`, `NOT_A_BUYER` ("find who replaced them"). Counter-case: "Brian Robins, CFO, Snowflake" joined
from GitLab in 2025 → correctly *not* treated as a job change. Still need: a mover into a real operating role.

---

## EC3: The most recent news is sensitive (`04_sensitive_signal.json`)

**Scenario.** CFO at a retailer that announced 12% corporate layoffs a week ago. That's the freshest,
most-covered story and would score highest on recency.

**Why it's realistic.** "Reference recent news" is the standard personalisation advice, and recent news
is disproportionately bad news (layoffs, breaches, lawsuits, departures).

**Naive behaviour.** "Saw the news about the restructuring. Ledgerline can help you do more with less!"
That's tone-deaf, and it burns the account.

**Our behaviour.** Sensitivity is judged by the LLM **and** enforced by code (`layoffs` / `legal` /
`security_incident` types are always `avoid`; keyword rules add `caution`). Avoid-signals are ineligible
as hooks, are passed to the draft as an explicit **do-not-mention** list, and QA blocks the draft if any
related term leaks. The rep gets a visible flag + a timing note. If the *only* recent news is sensitive,
the hook stage recommends **not sending now** (`BAD_TIMING`).

**Where.** `stages/score.py`, `stages/hook.py` (bad-timing rule), `stages/qa.py::sensitive_topics_avoided`.

**Tested branches.** Layoffs + other usable signals → draft avoids it; layoffs is the *only* news → `BAD_TIMING`,
`do_not_send`; a draft that leaks it → QA blocks, one auto-revision, then `QA_FAILED` surfaced to the rep; an
LLM-judged `avoid` on an ordinary signal type (CEO resignation) → also blocked (see D9).

**Live variant.** Any company with layoff coverage in the last few weeks plus a public exec quote.

---

## EC4: Thin footprint + hallucinated signal (`05_thin_signal.json`)

**Scenario.** Head of AP at a ~150-person private manufacturer. No interviews, no posts, little press.
The research model also "finds" a Series A whose URL never appeared in any search result.

**Why it's realistic.** Most mid-market finance people have almost no public footprint. And LLMs fill
gaps with plausible fiction, which is the core risk of automating research.

**Naive behaviour.** Either fabricate personalisation ("congrats on the Series A!") or silently fall
back to a template that pretends to be personal.

**Our behaviour.** Grounding check drops the invented signal (`UNGROUNDED_SIGNAL_DROPPED`). No signal
clears the 0.45 bar, so the hook stage switches to an honest **company/role-level** angle and flags
`LOW_SIGNAL`; confidence shows low on the dashboard; the draft is shorter and the rep note asks them to
add context (rep notes feed back into research + drafting on regenerate).

**Where.** `stages/score.py` (grounding), `stages/hook.py` (fallback ladder).

**Live note.** With code-run news search the model can only cite URLs our code fetched, so live hallucinated
sources are rare — but it did happen once in the clean-clone test (Josh Baer: `UNGROUNDED_SIGNAL_DROPPED`),
and the grounding check caught it. The offline test proves it deterministically (an invented Series A URL).

---

## Bonus: Excluded account (`06_excluded_account.json`)

Prospect works at a competitor (or an existing customer, or a do-not-contact domain). Stopped at
intake **before any API spend**: `do_not_send` with the reason. Cheap, deterministic, and exactly the
mistake that gets an SDR a stern Slack message.

---

## Input-level checks (bulk uploads, before any research spend)

CSV / PDF uploads are previewed, and code flags rows before they cost anything: missing name or company,
duplicates within the file, competitors / existing customers / do-not-contact domains, prospects already
researched in the last 7 days, and (PDF) names the AI "found" that don't appear in the PDF text. Covered by
`backend/tests/test_imports.py`; demo with `samples/prospects.csv` (it contains one of each problem).

## Ideas considered and parked (talk about these in the interview)

- **Prospect is a former customer / churned account**: needs CRM integration; out of scope.
- **Non-English prospect / market**: draft language should follow the prospect; prompt-level change.
- **Prospect has posted publicly against cold outreach**: would be a nice `avoid` signal type.
- **Duplicate prospect already contacted this week**: now caught at upload ("already researched in the last
  7 days"); a true send log would need CRM/email integration.
