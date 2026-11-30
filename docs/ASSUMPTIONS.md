# Assumptions

The FAQ says to treat ambiguity as part of the exercise: make an assumption, note it, move on.

1. **Who uses it:** an SDR/AE working a list, one prospect at a time (batch is a stretch goal). They
   review every draft before sending.
2. **What we sell:** a fictional AP-automation product ("Ledgerline", `config/seller_profile.yaml`).
   Relevance is always judged against a seller profile; swapping the YAML retargets the whole tool.
3. **Input:** name + company are required; title, domain, LinkedIn URL and rep notes are optional and
   may be wrong/outdated (that's EC2).
4. **Channel:** first-touch cold email (LinkedIn message supported via `channel`, same pipeline).
5. **Sources:** public news search only (Bing News + Google News RSS feeds, run by our code). No scraping,
   no LinkedIn, no paid enrichment, no logged-in pages. Trade-off: podcasts, personal posts and team pages
   are mostly invisible, so person-level hooks are rarer than with full web search (D13).
   **Model:** Gemini free tier (`gemini-3.5-flash-lite`); the free tier has no Google Search grounding quota.
6. **Recency window:** 12 months. Older is "stale" and not used as a hook.
7. **"Good" draft:** ≤ 120 words, opens with the hook, one specific question/CTA, every claim sourced,
   no banned phrases, readable paragraphs, genericness ≤ 2/5 by an LLM judge (3 → one automatic rewrite).
8. **Exclusions** (competitors, existing customers, DNC domains) are a static list here; in production
   they'd come from the CRM.
9. **Single tenant, single process.** SQLite and an in-memory event bus are fine at demo scale.
10. **Cost:** a live run is roughly 8–10 news searches + 7–9 model calls, 5–40 s. On the Gemini free tier
    and keyless news feeds it costs $0 (the UI shows "free"); the free tier's rate limits are the real
    constraint: ~15 calls/min (measured). The client paces itself at 14/min across all runs, so parallel
    runs wait (shown in the live view as "Pacing…") instead of failing. Each model also has a **daily** request
    quota; when one runs out the app switches to the next free model (D23).
11. **Access:** a deployed demo is protected by one shared password (`DEMO_PASSWORD`); no user accounts.
12. **Non-determinism:** live model output varies run to run (identity resolution most of all). The code
    paths are deterministic and tested offline; the live demo is recorded once and can be replayed.
