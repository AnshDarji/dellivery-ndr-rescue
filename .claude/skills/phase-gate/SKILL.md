---
name: phase-gate
description: Close a phase of docs/PLAN.md with evidence and a go or no-go decision. Use at the end of each build day, before a demo, and before submission.
---

1. Run the `quality-gate` skill. Stop here if it is red.
2. Test each acceptance check of the phase in `docs/PLAN.md` by using the real product. A check you could not run has not passed. Then run every view of `review-change`.
3. Fix confirmed critical and high findings now. Put the rest in `docs/PLAN.md` with a day, or drop them on purpose.
4. **Go** only if every acceptance check passed and no critical finding is open. Otherwise apply the cut order.
5. Update `docs/PLAN.md` (done, moved, cut) and `docs/build-log.md`. Commit and push.
6. Tell the user in a few plain lines: what works now, what does not, what is next, and what is needed from them.
