---
name: review-change
description: Self-review checklist for this project. Use after changing TMS writes, understanding, customer text, privacy or evals, and at the end of each phase.
---

Do this yourself, one view at a time. Use only the views the change touches. A finding counts only when you reproduced it; write the test, then fix it.

- **Safety:** duplicated, late and out-of-order messages; a yes to an old question or to a reminder; a crash or timeout after the write landed; two workers on one chat; midnight and Sunday; STOP at every step.
- **Language:** ten new messages per language you touched, typed the way people really type. Decide the right answer before running them. Wrong actions matter far more than "did not understand".
- **Privacy:** follow a phone number and an address through logs, errors, URLs and model prompts.
- **Evidence:** could the checks pass while this is broken? If yes, add a planted bug to `scripts/check.py`. Re-run every number a document quotes.
- **Judge:** read the README as a stranger with ten minutes. What is unclear, unproven or overclaimed?
