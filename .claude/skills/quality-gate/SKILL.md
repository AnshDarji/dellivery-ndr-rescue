---
name: quality-gate
description: Run every automatic check in this project and act on the result. Use before each commit, after merging parallel work, and when the user asks whether everything works.
---

Run `.venv/bin/python scripts/check.py`. It covers lint, tests, both eval sets, deliberate bugs that the tests must catch, and a scan for secrets and phone numbers.

- **Red:** fix the cause. Never lower a threshold, skip a test or edit an expected answer to get to green. If an expected answer is truly wrong, say so to the user and explain why before changing it.
- **Green:** report the numbers it printed, not "all good". The sample chats are templated and the rules were written after seeing them, so do not present 100% as real-world accuracy.
- **A new kind of bug got through:** add a check that would have caught it.
