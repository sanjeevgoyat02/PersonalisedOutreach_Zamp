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

The full word-for-word script, timings, fallbacks and a Q&A cheat sheet are in
[`VIDEO_SCRIPT.md`](VIDEO_SCRIPT.md).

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
