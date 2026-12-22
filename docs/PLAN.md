# Plan to 26 December

**Story:** a delivery rescue agent that can prove it never books twice, never promises money and never ignores STOP, even while the systems around it fail.

The original brief and judging criteria are not in this repo. When they arrive, check this plan against them first.

## Where we are (night of 22 December)
Done: discovery, TMS client, fake TMS, understanding in four languages, conversation engine, eval, automatic checks.
Not started: LLM step, backend, database, customer chat, ops console, deployment, README, architecture document, demo.

### Problems found in review, fix first
| # | Problem | Fix |
|---|---|---|
| 1 | A customer is asked "send the order back?", goes quiet, and gets a reminder that says "so we can deliver it". A "yes" to that reminder returns the order, which cannot be undone. | The reminder repeats the open question |
| 2 | After a silent handover to the desk, a customer who writes "yes, deliver tomorrow" gets no reply | A late reply reopens the chat |
| 3 | If the TMS is down when a customer says STOP, a new failed delivery for the same shipment starts messaging them again | Keep our own opt-out list and retry the TMS write |
| 4 | Reminders go out at any hour, including 00:15 | Send first messages and reminders only 09:00 to 20:00 IST |
| 5 | Polling uses up the 30 calls a minute, so customers waited about 40 s (median) in a simulation | Customer calls go first; polling uses what is left |
| 6 | Reading pages while deliveries close skips rows: 40 open ones were missed in one simulated sweep | Sweep repeatedly and compare with our own records |
| 7 | HTTP client logs full URLs at INFO, including pincodes | Turn that logger down and add a redaction filter |
| 8 | Tests do not notice if HELP is ignored, the city is wrong, an address is logged or the return reason is lost | One test and one planted bug for each |

## What makes it stand out
1. **Safety checker.** A program walks through every reachable conversation state, with duplicate messages and TMS failures, and checks our rules in each one. Few teams show proof instead of examples.
2. **Break-it panel.** A judge switches on TMS failures and duplicate messages, then chats. A simple agent beside ours double-books; ours does not.
3. **Rules first, LLM second, ask third.** The LLM sees masked text and only returns meaning. We show how much it adds over rules, and the cost in rupees per rescue.
4. **Desk that sees value.** Second-attempt deliveries first, a reason for every handover, and a 20% holdout so the return rate can be compared fairly.

## Phases
Each phase ends with the `phase-gate` skill.

**23 December: a working core**
- Fix problems 1 to 8. After an address fix, the agent asks for a day and books it.
- Backend and Postgres: chats, messages, write outbox, one worker at a time per chat, polling, reminders.
- LLM step behind a masking layer, tested with a fake model until Bedrock access exists.
- *Accept:* restarting the server mid-chat loses nothing. The same customer message sent twice writes once. Address fix, then "tomorrow morning", then "yes" gives one address update and one booking. No phone number or address in the model input or logs.

**24 December: what people see**
- Customer web chat. Ops console: live list, takeover, reasons, metrics, cost. Per-brand tone and allowed actions.
- Safety checker. Live sandbox run, including whether Sunday 27 December is refused.
- *Accept:* a new person completes a rescue on a phone without help. A desk agent takes over and the agent goes silent. The checker reports states explored and zero violations, and it catches a planted bug.

**25 December: proof and release**
- Break-it panel, deployment with a public link, new held-out chats, eval report with ranges and per-language scores.
- *Accept:* the link works from a phone on mobile data. With failures on, 100 chats give zero double bookings. Every number in the documents can be reproduced by a command.

**26 December: submit**
- README, architecture document, three-minute demo video, final fixes. No new features.
- *Accept:* a stranger runs the project from the README in ten minutes. The submission is in well before the deadline.

## If time runs short, cut in this order
1. Side-by-side simple agent, 2. holdout view, 3. per-brand tone, 4. webhook (polling is enough), 5. console polish.
Never cut: the safety rules, the four languages, the live link, the README.

## Needed from the team
| What | By | Without it |
|---|---|---|
| Original brief, judging criteria, submission time | 23 December | We may build the wrong thing well |
| TMS sandbox key | 24 December | No proof that it works on the real system |
| AWS access with Bedrock | 24 December | The LLM step stays a demo with a fake model |
| Hosting choice | 25 December | No public link |
| Hindi and Tamil speakers, 20 minutes each | 25 December | Message wording stays unreviewed |
