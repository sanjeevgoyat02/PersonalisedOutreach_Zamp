# Video script: Hookline (PS-3, personalised outreach), 5 minutes

What the brief asks for: *show the happy path running live, then at least one edge case; narrate what the
process is doing at each step, the decisions it makes, and anything interesting about how you built it.
Five minutes max, no slides, no editing.*

This script does that: a live happy path, three edge cases shown (two of them live on camera), and the
"how I built it" story: about 740 spoken words (≈ 5:00 at a natural pace), or ~650 (≈ 4:40) with the
**[cut if long]** lines dropped. **Bold lines are what you say.**
*Italic lines are what you do.* Lines marked **[cut if long]** can be dropped.

---

## Before you press record (15 minutes)

1. **Time of day:** record after the Gemini daily quota resets (midnight US Pacific ≈ **1:30 pm IST**). Runs
   are fastest then (~60 s for a full run). Don't burn quota on rehearsals that day: at most 1–2 full runs.
2. **Wake the site:** open https://hookline-us-uz27.onrender.com 2–3 minutes early and log in. A free server
   that was asleep takes ~30–60 s to wake.
3. **Warm-up (free):** on *New prospect*, run the **Bonus: Works at a competitor** card. It stops instantly
   and uses no AI quota, which confirms the site is awake. It also means the dashboard isn't empty at the end.
4. **Screen:** one browser tab, window about 1280×800, zoom 100–110%, bookmarks bar hidden, notifications off
   (macOS: Focus → Do Not Disturb). Record with QuickTime (File → New Screen Recording, choose your mic) or Loom.
5. **Have open on a second screen:** this file.
6. **Rehearse once with a timer** (reading only, no runs). If you're over 5:00, drop the [cut if long] lines.

**Run results vary slightly** (live news changes). The script has lines for each possible outcome; read the one
that matches what you see.

---

## 0:00 – 0:30 · The problem and what I built
*Screen: the dashboard.*

**"Hi, I'm Sanjeev. I picked problem statement 3: personalised outreach. Sales reps work lists of hundreds
of prospects. They can't spend twenty minutes researching each one, so they send templates with the name
swapped in, and reply rates show it.**

**I built Hookline. A rep names a prospect, it researches them, finds one real, recent thing worth saying,
drafts a short email grounded in it, and a human reviews it. Nothing is ever sent automatically."**

---

## 0:30 – 0:45 · Inputs, then start two runs
*Click **New prospect**.*

**"It takes a single prospect from this form, a CSV lead list, or a PDF like an event attendee list. These cards
are real, public people, one for each edge case I designed.**

**I'll start the layoffs case in the background, then run the happy path live: Jerome Rouquet, the new CFO
at Goodyear."**

*Click **Run** on **EC3: Freshest news is layoffs** → click **New prospect** again → click **Run** on
**Happy path**. Stay on this run.*

---

## 0:45 – 2:00 · The live run, stage by stage
*Point at each stage as it lights up on the left.*

**"There are seven stages, and you watch each one as it runs.**

**Intake and guardrails: competitors, existing customers and do-not-contact accounts are stopped here,
before we spend anything.**

**Identity: is this the right person, and still at this company? That comes first, because writing
confidently to the wrong person is the worst thing this tool could do.**

*Point at the blue search chips under Signal research.*

**Research: these are the actual searches. The AI plans the queries, but my code runs them against public
news, so every link we get back goes on a whitelist. No LinkedIn scraping; public sources only.**

**Verify and rank: any signal whose link isn't on that whitelist is dropped as made up. The AI gives its
opinion on how relevant and specific a signal is, but code computes the score: relevance, specificity,
recency with a 90-day half-life, source credibility, and a bonus if it's about the person, not just the
company. Layoffs, lawsuits and breaches can never be the opener.**

**That's the design rule throughout: the AI proposes, code decides."**

*If research is still running, fill with:*
**"It's on Gemini's free tier, so the app paces itself under the rate limit, and if a model runs out of
quota it falls back to another one automatically, instead of failing."** **[cut if long]**

---

## 2:00 – 3:00 · The result, and the human in the loop
*Right-hand panel. Point as you go.*

**"Here's the result. The hook: he's taking over as CFO, his first ninety days, and *why* that matters to
him.**

*Click **Sources searched** to expand it.*

**The draft is about a hundred words, and every factual claim is tied to a signal. These are the only links
the AI was allowed to cite.**

*Scroll to **Quality gate**.*

**Before a person ever sees it, the quality gate runs twelve checks: length, clichés, placeholders, every claim
sourced, no hint of held-back news, and an AI reviewer for genericness. A generic or badly formatted draft gets
one automatic rewrite.**

*Scroll to **Signals**. If a row is greyed out or marked sensitive/avoid, point at it:*
**This table shows what it *didn't* use and why. Here, Goodyear's plant-closure news was held back as
sensitive.**
*(If nothing is greyed out, say instead: "and here's every signal it found, with its score.")*

*Scroll back to the draft. Add a few words to the body → click **Approve & copy**.*

**The rep stays in control. They can edit, regenerate with an instruction, or try a different angle. I'll
tweak a line and approve. It's copied to my clipboard and the edit is recorded. Nothing is sent."**

---

## 3:00 – 3:35 · Edge case 3: the freshest news is bad news
*Dashboard → click the **Kelly Steckelberg / Canva** run (it finished in the background).*

**"Now the edge cases. I designed four, plus a bonus.**

**Edge case three: Canva. Their freshest news is a 22% layoff. A naive tool would open with 'saw the news about
your restructuring'."**

*Point at the amber flag "Sensitive news held back".*

*If the status is **Do not send** (bad timing):*
**"Here the layoffs are flagged and held back, and since nothing else usable turned up, it recommends not
sending at all right now. That's a judgement a good rep would make."**

*If the status is **Ready for review**:*
**"Here the layoffs are flagged and held back, the draft uses a different angle, and the quality check
would block it if it even hinted at the cuts."**

---

## 3:35 – 4:05 · Edge case 1, live: is this even the right person?
*New prospect → **Run** on **EC1: Name matches, job doesn't** (David Kim, Atlas).*

**"Edge case one: identity. 'David Kim, CFO, Atlas': a very common name and a generic company name."**

*It pauses within ~5–20 seconds.*

**"It pauses instead of guessing, and shows the rep what it found** *(if a candidate is shown: "here the only
match is a lawyer, not a CFO, so probably a different person")*. **The rep can pick the right person, or
proceed with their own details, and the draft is clearly flagged as unverified."**

---

## 4:05 – 4:35 · Edge cases 2 and 4, and the competitor
*Dashboard. Point at the competitor run from your warm-up.*

**"Edge case two is a stale CRM. Max Chan is listed at Enbridge, but he's been announced as Suncor's CFO. It
detects the move, researches the new company, and tells the rep to update the CRM. If someone moved into a
board seat instead, like Snowflake's former CFO, it says don't contact them, find their replacement.**
**[cut if long]**

**Edge case four is a thin public footprint. When there's no personal news, it uses a company or role angle and
labels it that way, instead of faking personal detail.**

**And someone at a competitor is stopped in milliseconds, before any research."**

---

## 4:35 – 5:00 · The dashboard, how it's built, close
*Dashboard: point at the tiles, then the run table.*

**"The dashboard shows every run, its status, and what the process caught.**

**It's FastAPI, React and SQLite, on Gemini's free tier, deployed on Render behind a password. Every edge case
has an automated test that runs with no network: sixty-four in total.**

**So: the AI proposes and code decides, every claim is grounded in a real source, and a human approves before
anything goes out. Thanks."**

*Stop recording.*

---

## If something goes wrong on camera

| Problem | What to do and say |
|---|---|
| A stage is slow (you see "Pacing…") | Keep talking; it's a talking point: *"free-tier rate limit, so it paces itself instead of failing."* |
| The happy path fails or hangs > 2 min | *"Free-tier API hiccup."* Open the dashboard and narrate a finished run instead, or re-record. |
| Site shows the login page | Log in again; the password is the one you set in Render. |
| Gemini is down / out of quota | Record locally from the recorded runs: `CACHE_DIR=data/demo_cassettes LLM_CACHE=replay AS_OF=2026-11-30 make dev`, open http://localhost:5173, and say on camera: *"this replays recorded research through the same pipeline."* In replay, the only regenerate that works is typing exactly **shorter, less formal**. |
| EC1 doesn't pause (rare) | Run **EC1: Can't confirm who this is** (Michael Lee, Summit) instead. |

---

## Cheat sheet (for questions afterwards, not for the video)

| Topic | Answer |
|---|---|
| **The problem** | SDRs send templates because research takes 20 min per prospect. Automate research → hook → draft, keep a human approving. |
| **The pipeline** | 7 stages: intake & guardrails → identity → research → verify & rank → hook → draft → quality gate → human review. |
| **Core rule** | *AI proposes, code decides.* Thresholds, scoring, grounding, exclusions and status changes are Python, so they're testable and explainable. |
| **Grounding** | Code runs the searches (Bing News + Google News RSS); returned links = whitelist; a signal citing anything else is dropped; every draft claim names a signal; QA blocks unsupported claims. |
| **Score** | 0.35 relevance + 0.25 specificity + 0.20 recency (90-day half-life) + 0.10 source credibility + 0.10 about-the-person bonus. Below 0.3 relevance = unusable. |
| **Edge cases** | EC1 wrong/unconfirmable identity → pause. EC2 stale CRM / job change → retarget + "update CRM"; board seat → don't contact. EC3 sensitive freshest news → held back, or "bad timing, don't send". EC4 thin footprint → company/role angle, labelled, nothing faked. Bonus: competitor → stopped at intake. |
| **Why those edge cases** | They're the four ways personalisation goes *wrong* in real life: wrong person, outdated job, tone-deaf hook, invented detail. |
| **Inputs** | Form, CSV (flexible headers; preview flags duplicates, competitors, missing fields, recently researched), PDF (AI lists people; code keeps only names that appear in the PDF text). Max 25 per batch. |
| **Seller** | Fictional "Ledgerline", AP automation agents; rep "Jordan Reyes". Defined in `config/seller_profile.yaml`; relevance is judged against it. |
| **AI** | Gemini 3.5 Flash-Lite (free tier), structured JSON output. Fallbacks: 3.1 Flash-Lite → 3.1 Flash-Lite preview → 3 Flash preview. Paced at 14 requests/min. Claude also supported (`LLM_PROVIDER=anthropic`). |
| **Why not LinkedIn** | Scraping behind a login breaks terms of service; public news only. It's a deliberate trade-off: misses LinkedIn posts and podcasts. |
| **Stack** | FastAPI + SQLite (Python), React 19 + TypeScript + Tailwind, live updates over Server-Sent Events, Docker on Render, shared-password gate. |
| **Testing** | 64 offline tests with a fake AI (every edge case end-to-end, no key, no network); recorded demo runs replay with `make verify-demo`; full browser check of the live site. |
| **Interesting finds** | Testing the deployed site found a path-traversal bug that could have exposed the API key; fixed with a regression test (D26). Live runs caught real false positives (e.g. "Canvas hack" matched "Canva"; a lawyer matched for "CFO") and each became a code rule + test. |
| **Cost** | Free on Gemini's free tier; about 8–10 searches + 7–9 model calls per prospect. |
| **Limits (be honest)** | Draft quality is good, not brilliant, on the free model. Identity results vary run to run. Free hosting sleeps and resets history. Next: learn from reps' edits, CRM export, more sources. |
| **Decisions log** | `docs/DECISIONS.md` (D1–D27). Edge cases: `docs/EDGE_CASES.md`. Process map: `docs/PROCESS_MAP.md`. |
