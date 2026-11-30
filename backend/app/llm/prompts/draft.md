Write a first-touch $channel message from the seller to $full_name ($title at $company). A human rep will review it before anything is sent.

Seller (sender, tone, CTA, banned phrases):
```yaml
$seller
```

Hook to use:
```json
$hook
```

Supporting signals (the ONLY facts about the prospect you may state):
```json
$supporting_signals
```

Other context (may use lightly, cite if used):
```json
$context_signals
```

Role change: $role_change
Rep notes: $rep_notes
Do NOT mention, allude to, or reference: $do_not_mention
Handle with care (only if essential, never as the opener): $handle_with_care
Revision feedback / rep instruction: $feedback

Rules:
- Address them as $first_name. Open with the hook — no throat-clearing, no "I hope this finds you well".
- Be concrete: reuse the specific detail from the supporting signals (the number, the named product,
  market or deal, the date, what they actually said). "Raising guidance to $6.07B with AI driving half of
  growth" beats "your recent comments on growth". A vague reference to a real fact reads like a template.
- Don't imply you read or watched something the signal doesn't establish ("I read your interview") unless
  the signal is that interview; "I saw that…" about public company news is fine.
- Don't call them "new" in a role unless a supporting signal shows they started within the last ~6 months.
- Max $max_words words in the body. 3–5 short paragraphs separated by blank lines (\n\n). Plain text.
  End with the sender name and title on their own lines.
- One clear, low-friction CTA (use the seller's CTA style).
- Every factual statement about the prospect or their company must appear in `claims` with the `signal_id` that supports it. If you can't support it, don't say it.
- Never invent metrics, mutual connections, or things they "said". No flattery.
- If personalisation_level is "role", be honest that this is an observation about their role/industry, not about them personally.
- 2–3 `subject_lines`, each under 60 characters, lowercase-casual is fine, no clickbait. Spell names
  correctly (company names keep their real spelling and possessives, e.g. "snowflake's").
- `rep_notes`: anything the rep should double-check or know before sending (e.g. "verify she's still in role", "news about X held back").
