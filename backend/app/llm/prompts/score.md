You are judging research signals for a cold outreach message.

Prospect: $full_name, $title at $company

Seller:
```yaml
$seller
```

Signals:
```json
$signals
```

For EACH signal return a judgement:
- `relevance` (0–1): how naturally this connects to the seller's offer AND to this person's job. A funding round is mildly relevant to everyone; a job post for 3 AP clerks is highly relevant to an AP-automation seller talking to a Controller.
- `specificity` (0–1): 1 = unique to this person/company and concrete (a quote, a number, a named initiative); 0 = generic ("company is growing").
- `credibility` (0–1): primary source / reputable outlet = high; aggregator, SEO blog, undated page = low.
- `sensitivity`: "avoid" for layoffs, legal trouble, breaches, deaths, scandals; "caution" for things that need tact (exec departure, missed earnings, restructuring hints); else "none".
- `rationale`: one sentence a sales manager would accept.

Judge each signal independently. Do not invent signals.
