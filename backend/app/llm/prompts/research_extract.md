Convert these research notes into the JSON schema: one `signals` entry per distinct, concrete finding.

What makes a good signal (a rep will open a cold message with it):
- A **specific** fact: a number, a named product/market/acquisition, a dated event, or something the person
  actually said. "Raised its FY guidance to $4.4B on AI demand" is a signal; "revealed details regarding
  financial performance" is not. Pull the specifics from the headline and snippet text.
- One fact per signal. Two articles about the same event = one signal (use the most informative source).
- Prefer the last 12 months. Include older items only if they explain something current.
- Work through the results one by one. Aim for 5–10 signals when the results support them; fewer is fine
  if the material is thin. Never pad.

Rules:
- `summary`: one neutral, factual sentence stating the specific fact. No adjectives the source doesn't use.
- `evidence_quote`: a short snippet (under 25 words) copied from the headline/snippet text, or null.
- `source_url`: MUST be copied exactly from the source list below. If a finding has no URL in the list, drop it.
- `published_date`: ISO yyyy-mm-dd from the result's date (page_age) when the text doesn't say, else null.
- `type` / `level`: pick the closest values. `person` only if the person themself said/did it or it is
  about them specifically. Sensitive news (job cuts, lawsuits, breaches, departures) uses layoffs / legal /
  security_incident or is still reported — never skip it, it is handled carefully downstream.
- Use only facts in the search results. The research brief is context, not evidence.
- Put anything useful that isn't a signal (e.g. "company is private, little press") in `research_notes`.

Research notes:
$notes

Source list:
$sources
