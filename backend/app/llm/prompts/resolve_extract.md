Convert these identity-research notes into the JSON schema.

Rules:
- `status`: "resolved" if exactly one candidate clearly matches; "ambiguous" if two or more plausible candidates exist; "not_found" if nothing credible.
- `candidates`: one entry per plausible person, ids "c1", "c2", ... `confidence` is 0–1 that THIS candidate is the person the rep means, considering name, title and company match. Use only facts in the notes.
- `source_url` must be one of the URLs in the source list.
- `role_change`: fill ONLY if the notes show the person LEFT the rep-provided company and now works somewhere
  else. If they currently work at the rep-provided company (even if they joined it recently from elsewhere),
  this is null. Prefer the most recent dated evidence; a newer article beats an older one.

Research notes:
$notes

Source list (the only URLs you may use):
$sources
