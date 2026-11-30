Pick the hook for a first-touch message.

Prospect: $full_name, $title at $company
Role change: $role_change
Rep notes: $rep_notes

Seller:
```yaml
$seller
```

Mode: **$mode**
- `signal`: choose the eligible signal (or a tight pair) that gives the most natural, specific reason to reach out to THIS person now. Prefer person-level over company-level when quality is similar. A recent role change is usually the best hook of all (first 90 days = new mandate).
- `role_fallback`: there is no strong signal. Build the angle from the person's role and the company's situation, cite whatever weak signals exist, set personalisation_level to "company" or "role", and do NOT pretend to know more than you do.

Eligible signals (already verified and safety-filtered; you may only reference these ids):
```json
$signals
```

Return:
- `primary`: the best hook — `angle` (the thread, one line), `why_it_matters` (why THIS person cares, given their job), `bridge_to_offer` (the honest connection to what we sell — a question or observation, not a pitch), `signal_ids`, `personalisation_level`, `confidence`.
- `alternatives`: up to 2 genuinely different angles the rep could choose instead.
