# Process map

```mermaid
flowchart TD
    A[Rep enters prospect<br/>name · company · title · notes] --> B[1 Intake & guardrails]
    B -->|competitor / customer / DNC| X1[DO NOT SEND<br/>no research spend]
    B --> C[2 Identity resolution<br/>model plans searches · code runs news search]
    C -->|ambiguous / low confidence /<br/>finance title vs non-finance match /<br/>no match + bare company name| P[PAUSE: rep picks or proceeds]
    P --> C
    C -->|role change| C2[retarget to new company<br/>re-check exclusions · flag CRM stale]
    C2 -->|new company is excluded| X1
    C2 -->|moved to board / advisor seat| X3[DO NOT SEND<br/>not a buyer, find replacement]
    C2 --> D
    C --> D[3 Signal research<br/>code-run searches + sensitive-headline safety net]
    D --> E[4 Verify & rank<br/>grounding · recency · sensitivity · relevance · score]
    E --> F[5 Hook selection]
    F -->|no usable signal + recent sensitive news| X2[DO NOT SEND<br/>bad timing, revisit later]
    F -->|no strong signal| F2[role/company-level angle<br/>flag LOW_SIGNAL]
    F2 --> G
    F --> G[6 Draft<br/>every claim → signal id · signature added by code]
    G --> H[7 Quality gate<br/>deterministic checks + LLM judge]
    H -->|blocking issue or genericness 3/5,<br/>revision left| G
    H --> R[AWAITING REVIEW]
    R -->|edit + approve| OK[APPROVED, copied; rep sends]
    R -->|reject| NO[REJECTED]
    R -->|regenerate / pick alt hook| F
```

## How research works (live)

The model never browses. For identity and research, **the model proposes search queries, our code runs
them** against public news search (Bing News + Google News RSS: keyless, no scraping, no logins), and the
model extracts structured facts from the results. Code always adds two searches of its own
(`"Name" Company`, and `Company` for latest news). **Every URL our code fetched is the grounding
whitelist**: a signal citing anything else is dropped. (With `LLM_PROVIDER=anthropic`, Claude's server-side
web search fills the same role.)

## Stages

| # | Stage | What happens | Decision points (in code) | Output |
|---|-------|--------------|---------------------------|--------|
| 1 | **Intake & guardrails** | Normalise name/company/domain; check competitor, customer, do-not-contact lists | Excluded → `stop` before any API spend | `target` |
| 2 | **Identity resolution** | Search for the person; list plausible matches; detect a job change | conf < 0.70, top-2 within 0.15, or model says ambiguous → **pause**; rep's title is finance but best match isn't → **pause**; nothing found and no website/LinkedIn → **pause**; role change → retarget + re-check exclusions; moved into board/advisor/investor seat → **stop** (`NOT_A_BUYER`); "new" company is the one on the list → not a role change | resolved `target`, `role_change` |
| 3 | **Signal research** | Searches (seeded + model-planned), extraction to typed signals, then a code safety net adds any sensitive headline (layoffs / legal / breach) naming the company that the model skipped | none found → `LOW_SIGNAL` | `signals[]` + URL whitelist |
| 4 | **Verify & rank** | LLM judges relevance / specificity / credibility / sensitivity; code computes recency, grounding, overrides, final score | URL not fetched → drop; > 365 days → stale; layoffs/legal/breach → `avoid`; relevance < 0.3 → not usable; caution → ×0.6 | `scored_signals[]` |
| 5 | **Hook selection** | LLM picks primary + alternatives; code validates signal ids and computes confidence | no strong (≥ 0.45) signal → role/company fallback; no usable signal + sensitive news ≤ 30 days → `stop` (bad timing) | `hook_choice` |
| 6 | **Draft** | LLM writes subject lines + body; lists every factual claim with its signal id; do-not-mention list injected; placeholder proof points withheld; code appends the signature if missing | n/a | `draft` |
| 7 | **Quality gate** | Deterministic: length, placeholders, clichés, claims grounded, held-back topics absent, formatting, subject length, first name. LLM judge: genericness, unsupported claims, hints at held-back news, tone | blocking failure or genericness 3/5 → 1 automatic rewrite; still blocking → `QA_FAILED`, rep must fix | `qa` report |
| 8 | **Human review** | Rep edits, picks subject, approves (copies), rejects, regenerates with an instruction, or picks an alternative hook | n/a | final message + edit telemetry |

## Score formula (stage 4)

```
score = 0.35·relevance + 0.25·specificity + 0.20·recency + 0.10·credibility + 0.10·[person-level]
recency = 0.5 ^ (age_days / 90)      unknown date → 0.30      > 365 days → stale (ineligible)
sensitivity "caution" → score × 0.6 ;  "avoid" → ineligible (still listed + flagged)
relevance < 0.30 → ineligible ("not relevant to what we sell"); sensitivity is checked first
```
Weights are in `pipeline/stages/score.py::WEIGHTS`. Why these weights → `DECISIONS.md` (D6).

## Status machine

`queued → running → needs_input → (rep resolves) → running → awaiting_review → approved | rejected`
`running → do_not_send` (guardrail) · `running → failed` (exception / timeout, visible in UI)
