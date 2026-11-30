# The brief (from the ASA Case Study Candidate Guide)

## PS-3 · GTM: personalised outreach, from prospect to draft

> Build a process that takes a prospect as input and produces a personalised outreach draft as output,
> grounded in something real about that person, ready for a human to review before it goes anywhere.
> You decide how to find signal, how to judge what's relevant, and how to turn it into a message worth sending.

Context: SDRs working lists of ~200 prospects can't spend 20 minutes researching each, so they send
templates with the name swapped in, and reply rates show it. The signal exists (LinkedIn activity,
company news, job postings, funding, exec interviews, press). The job being automated: a rep names a
target → the process does the research → identifies the most relevant hook → surfaces a draft worth
reviewing (not a template with the name filled in). **The human stays in the loop before anything sends.**

**Edge cases: you define them.** 2–4 realistic, non-trivial scenarios where the process must behave
differently from the happy path. "The edge cases you choose tell us how well you understand the problem."

## Deliverables (Day 7)

1. **A working automated process, live and runnable.** Accepts real input, runs the logic, produces a
   real output. Any stack. **The UI is part of the grade**: an intuitive interface with a **live run
   view** (each stage as it executes) and a **dashboard** (history, status, outputs across runs).
2. **A 5-minute demo video**: happy path live, then at least one edge case, narrated (what each step does,
   decisions made, how it was built). No slides, no editing needed.

Then, if it moves forward: **a live interview demo**. Run the happy path + prepared edge cases in real
time, then discuss decisions. A demo that breaks live is hard to recover from: rehearse.

## Guidance worth re-reading

1. Map the process on paper before building (→ `PROCESS_MAP.md`).
2. Happy path end-to-end first, then edge cases one at a time.
3. Use AI tools deliberately; be able to explain why each one is there.
4. Prepare and rehearse demo runs.
5. Submit something that runs, even if imperfect. Be honest about what's left.

FAQ notes: ambiguity is part of the exercise (make an assumption, note it → `ASSUMPTIONS.md`). For PS-3,
use real public information about real companies, or plausible made-up ones. No Zamp or Pace.
