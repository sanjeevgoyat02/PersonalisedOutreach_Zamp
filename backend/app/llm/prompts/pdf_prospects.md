Below is the text extracted from a PDF a sales rep uploaded. It may be an event attendee list, a lead list,
a LinkedIn profile saved as PDF, or similar. List every **person** in it who could be a sales prospect.

For each person return:
- `full_name`: exactly as written in the document (don't fix spelling, don't add middle names).
- `company`: their current employer as written, or null if the document doesn't say.
- `title`: their current job title as written, or null.
- `company_domain`: only if a company website/domain appears for them, else null.
- `linkedin_url`: only if a LinkedIn URL appears for them, else null.

Rules:
- Only people actually named in the text. Never guess or complete names, companies or titles from memory.
- For a LinkedIn profile PDF, return the profile owner once, with their *current* role (the first/most recent
  experience entry), not past employers.
- Skip people who are clearly not prospects (event organisers' support emails, the document author's
  signature block, speakers' assistants), and say so in `notes`.
- Put anything the rep should know (e.g. "some rows have no company") in `notes`.

Document text:
```
$text
```
