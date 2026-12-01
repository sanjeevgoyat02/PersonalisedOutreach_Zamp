# Demo script

## Before recording (10 minutes)

1. `make dev` (or the deployed URL). Open http://localhost:5173 at **1280×800**, browser zoom 100%, one tab.
2. Start from a **clean dashboard**: stop the server, move `data/hookline.db` aside, start again.
3. Pick a mode:
   - **Live** (preferred, it's the point of the brief): `.env` as normal. A run takes ~15–60 s.
   - **Replay** (if Gemini is rate-limited or the network is flaky):
     `CACHE_DIR=data/demo_cassettes LLM_CACHE=replay AS_OF=2026-11-30 make dev`. Runs look live (~10 s) and
     show "(replaying recorded research…)". Say so on camera: *"this is a recorded run of the same pipeline."*
     In replay, only the recorded regenerate works: type exactly **shorter, less formal**.
4. Rehearse once, end to end, with a timer. Close Slack/notifications.
5. **Protect the free quota:** each Gemini model has a daily request limit (resets at midnight US Pacific).
   Rehearse the day before; on the day, do at most 1–2 warm-up runs. The app falls back to other free models
   automatically, and replay mode needs no quota at all.

## The 5-minute video

The brief: *happy path live, at least one edge case, narrate what happens and why.* Script below shows two
edge cases plus a 10-second third; drop EC2 if you're running long.

| Time | Do | Say (roughly) |
|------|----|---------------|
| **0:00–0:25** | Dashboard (empty or a few runs) | "SDRs can't spend 20 minutes researching each of 200 prospects, so they send templates. Hookline does the research, finds one real thing worth saying, drafts a short message, and a person approves it. **Nothing is ever sent automatically.**" |
| **0:25–0:40** | *New prospect* → point at the form and the **Demo prospects** panel | "A rep just types a name and company. These are real, public people. Every run does live research." |
| **0:40–2:00** | **Happy path** → *Run* on Jerome Rouquet, Goodyear. Narrate as stages light up | **Intake:** "First, guardrails: competitors and existing customers are stopped *before* we spend anything." · **Identity:** "Is this the right person, still at that company? He just joined Goodyear from Visteon, so the list is current." · **Research:** point at the search chips: "The AI *plans* the searches, but **our code runs them** against public news. That matters next." · **Verify & rank:** "Every signal must cite a link our code actually fetched, or it's dropped as made up. Then code scores relevance, recency, specificity; the AI only gives opinions." |
| **2:00–2:45** | Scroll right panel: hook → draft → quality gate → signals | **Hook:** "One angle, and *why it matters to him*: a new CFO, first 90 days." · **Draft:** "Every factual claim is tied to a source; click one" (open a source link). · **Quality gate:** "Twelve checks before a human sees it: length, no clichés, every claim sourced, and an AI reviewer for genericness." · **Signals:** point at a struck-out one: "This one was dropped as sensitive / not relevant, and here's why." |
| **2:45–3:05** | Edit one word in the draft → **Approve & copy** | "The rep edits, approves, it's copied to the clipboard. We record what they changed. That's how you'd tune it over time." |
| **3:05–3:50** | **EC3** → *Run* Kelly Steckelberg, Canva | "Canva recently cut 22% of its staff. That's the freshest news, and a naïve tool would open with it." Point at the amber flag **Sensitive news held back** and the struck-out layoffs signal. "Code marks layoffs, lawsuits and breaches as never-an-opener, and QA blocks the draft if it even hints at them. If that's the *only* news, it recommends not sending at all for now." |
| **3:50–4:25** | **EC1** → *Run* David Kim, Atlas | "Common name, generic company name. Writing confidently to the wrong person is the worst thing this tool could do." Run **pauses**: "So it stops and asks. The rep can confirm, or proceed with it clearly flagged as unverified." |
| **4:25–4:40** | *(optional)* **Bonus** → *Run* Chen Amit, Tipalti | "Works at a competitor: stopped in milliseconds, before any research." |
| **4:40–5:00** | Dashboard | "Everything is logged: status, the hook, what the process caught. The design rule throughout: **the AI proposes, code decides**, every claim is grounded, and a human approves. It also takes CSV lead lists and PDFs in bulk. Next I'd add learning from reps' edits and a CRM export." |

**If a live run is slow** (rate limits show as "Pacing…" in the timeline): keep talking over it; that line is
itself a talking point ("free-tier API, so it paces itself instead of failing"). If it fails, open a finished
run from the dashboard and narrate that.

**If they ask "what inputs does it take?"** (the brief lists PDF / form / CSV): New prospect → *Upload CSV list*
→ `samples/prospects.csv` → point at the preview: "one duplicate, one competitor, one missing company — all
caught by code before any research spend" → *Research 3 prospects* → the dashboard turns into a batch inbox.
*Upload PDF* → `samples/prospect_list.pdf` → "the AI reads the people out; code only keeps names that
actually appear in the PDF." (The PDF read is one AI call; a batch is a few live runs, so keep lists short.)

## Live interview run order (all one click on /new → "Demo prospects")

1. **Happy path** — Jerome Rouquet, Goodyear: new-CFO hook, every claim sourced, QA checks.
2. **EC3** — Kelly Steckelberg, Canva: layoffs held back (or "bad timing, don't send yet").
3. **EC1** — David Kim, Atlas: pauses. Click "proceed with my details" → runs, flagged unverified.
   Backup: Michael Lee, Summit → pauses (nothing public matches).
4. **EC4** — Josh Baer (ACVB, with website): thin footprint → company/role-level angle, nothing faked.
5. **EC2** — Max Chan, Enbridge → detects the move to Suncor CFO (announced: "starts 2027-01-04", not "moved"); Mike Scarpelli → board member → do not send.
6. **Bonus** — Chen Amit, Tipalti → stopped at intake in ~0 ms.

Morning of: `make demo` (news changes overnight; check the cards still hold). Re-record if needed:
`make record-demo AS_OF=<date>` then `make verify-demo AS_OF=<date>`, and replay with that same date.

## Likely questions → where the answer lives
- "Why this hook?" → score breakdown in the signals table + `PROCESS_MAP.md` formula + D6
- "How do you stop hallucinations?" → our code runs the searches; grounding whitelist; claims → signal ids; QA (D3, D13)
- "What if it's wrong about who the person is?" → EC1 pauses (D14, D16)
- "Why Gemini / why news search?" → free tier has no search grounding; trade-offs (D13)
- "What breaks under load?" → rate limits → client-side pacing (D19)
- "Cost per prospect?" → run header: free on Gemini free tier; ~8–10 searches + 7–9 model calls
- "Why not n8n?" → D1
- "Where does it fail?" → live identity results vary run to run; news search misses LinkedIn/podcasts (EDGE_CASES caveat)
