---
name: build-slice
description: How to build any feature or fix in this project, from acceptance check to pushed commit. Use whenever code, prompts, templates or evals are about to change.
---

A slice is the smallest piece that a user, the desk or a judge could notice.

1. **Pin it down.** Write one or two acceptance checks: exact input, exact expected result. Take them from `docs/PLAN.md` if they are there. If the slice touches a rule in CLAUDE.md, name the rule.
2. **Test first.** Add the failing test, or the eval chat, and see it fail for the right reason.
3. **Build the simplest thing that passes.** No options, layers or settings that nothing uses yet.
4. **Try to break it.** Run the real path yourself, not only the tests. For a screen, open it in the browser at phone and laptop width and look at the screenshot. For the TMS, make each call fail once.
5. **Run the gate:** `.venv/bin/python scripts/check.py`.
6. **Review** with the `review-change` skill when the slice touches writes, understanding, customer text, privacy or an eval. Skip it for docs and styling.
7. **Record.** If something surprised you, add it to `docs/build-log.md`: what happened, why, what changed. Update any document that is now wrong.
8. **Commit and push.** One slice, one commit.

Stop and ask the user only for things that are theirs to decide: keys, money, publishing, or a change to a rule in CLAUDE.md.
