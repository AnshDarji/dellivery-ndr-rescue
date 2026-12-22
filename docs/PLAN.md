# Plan to 26 December

**Story:** a delivery rescue agent that can prove it never books twice, never promises money and never ignores STOP, even while the systems around it fail.

Working deadline: **Saturday 26 December, 23:59 IST**. The organisers' rules page says the 26th and other pages say the 27th, so we use the earlier one.

## How it is scored
Half is the project: automated tests on our live link, 100 points plus up to 30 bonus, capped at 100. Half is a 20-minute AI walkthrough of the code, one attempt. **A mandatory item counts only if it works on the live link.**

| Area | Points | Where we are |
|---|---|---|
| Discovery note (max 2 pages) | 10 | Draft done, needs the changes below |
| TMS integration | 15 | Client done, not run against the live sandbox |
| Conversation agent, hidden chats | 20 | Rules done, LLM step missing |
| Write-back and timeline | 15 | Writes done, timeline missing |
| Ops console | 15 | Not started |
| Safety | 10 | Opt-out and promises done, masking missing |
| Engineering: deployment, docs, tests | 15 | Tests done, no live link |
| Bonus | +30 | Hindi and Tamil script and pincode check work offline |

**Test hooks, exact shapes, switched on by `EVAL_HOOKS_ENABLED`:**
- `POST /api/eval/conversations` `{"awb","tms_api_key"}` returns `{"conversation_id","messages":[{"text"}]}`
- `POST /api/eval/conversations/{id}/messages` `{"text"}` returns `{"messages":[{"text"}]}` only after any TMS write has finished

## Where we are (night of 22 December)
Done: discovery, TMS client, fake TMS, understanding in four languages, conversation engine, eval, automatic checks.
Not started: LLM step, backend, database, customer chat, ops console, deployment, README, architecture document, demo.

### Problems found in review, fix first
| # | Problem | Fix |
|---|---|---|
| 1 | A customer is asked "send the order back?", goes quiet, and gets a reminder that says "so we can deliver it". A "yes" to that reminder returns the order, which cannot be undone. | The reminder repeats the open question |
| 2 | After a silent handover to the desk, a customer who writes "yes, deliver tomorrow" gets no reply | A late reply reopens the chat |
| 3 | If the TMS is down when a customer says STOP, a new failed delivery for the same shipment starts messaging them again | Keep our own opt-out list and retry the TMS write |
| 4 | Reminders go out at any hour, including 00:15 | Reminders only 09:00 to 20:00 IST. First messages stay within the 30-minute target, and the test hooks always answer |
| 5 | Polling uses up the 30 calls a minute, so customers waited about 40 s (median) in a simulation | Customer calls go first; polling uses what is left |
| 6 | Reading pages while deliveries close skips rows: 40 open ones were missed in one simulated sweep | Sweep repeatedly and compare with our own records |
| 7 | HTTP client logs full URLs at INFO, including pincodes | Turn that logger down and add a redaction filter |
| 9 | A second chat about the same shipment reuses the key, so the TMS replays the first booking. We would confirm the new date while the old one stands. | Compare the reply with what we asked for; if they differ, tell the desk |
| 10 | We refuse "this evening" from 15:00, but the brief allows today. A test chat could fail on this. | Refuse only slots that are over: morning from 12:00, afternoon from 17:00, evening from 21:00 |
| 8 | Tests missed 20 of the bugs planted in review | Mostly closed on 22 December (`tests/test_promises.py`). Left: address in HTTP logs, a rule that catches promises made without the listed words |
| 11 | Only 38 of 60 new realistic messages are understood correctly (`eval/run_messages.py`). Weakest: Tamil in English letters | The LLM step, scored on new messages it was not tuned on. Fix the wrong dates in the rules |

## What makes it stand out
One line: *the LLM understands, code decides, templates speak, and every decision can be explained.*
1. **Explain any shipment.** Each step is stored: what the customer said (masked), what we understood, the rule used, the yes, the TMS write. This is also our answer to the walkthrough's "wrong reschedule" role-play, with a safe correction by the desk.
2. **Proof, not claims.** A reliability page runs chats while the TMS fails and shows double bookings. A checker tests the safety rules in every state it can reach. A quality page shows scores per language.
3. **A console about money.** Handovers sorted by rupees at risk, with a short note on each. Cost per rescue against the ₹10 limit.
4. **Ready for a real rollout.** 20% holdout group, and settings per brand.

## Stack
FastAPI, React with TypeScript (Vite), Postgres, one Docker image. AWS EC2 with CloudFront. AI: Groq for English, Hindi and Hinglish, Gemini for Tamil, always behind masking. Tamil typed in English letters goes to Gemini too. Models are chosen by our eval. No agent framework, queue or websockets.

## Phases
Each phase ends with the `phase-gate` skill.

**23 December: live link and correct outcomes**
- Fix the problems above. After an address fix, the agent asks for a day and books it.
- FastAPI, Postgres, the two test hooks, stored steps and writes. **Deploy the same day**, then keep deploying.
- Masking and the LLM step for messages the rules do not understand.
- *Accept:* both hooks work on the public HTTPS link. A lost TMS response still gives exactly one write. Restarting the server mid-chat loses nothing. No phone number or address reaches a model or a log.

**24 December: the desk can run it**
- Polling, webhook, reminder and handover. Customer chat. Console: list, filters, conversation with its steps, takeover, metrics. Check the Sunday rule on the sandbox.
- *Accept:* in a private window: start as a Tamil customer, open the console, take over, hand back.

**25 December: proof**
- Reliability page, quality page, safety checker, desk correction, brand settings, 40 hidden-style chats.
- *Accept:* pages show real numbers. With failures on, 100 chats give zero double bookings.

**26 December: submit by evening**
- README (setup, test login, feature status, AI usage log), ARCHITECTURE.md (diagram, data model, trade-offs), three-line summary, walkthrough practice. Run the `final-review` workflow once, after asking the user. No new features.
- *Accept:* link and repo open in a private window; no secrets in the git history.

## If time runs short, cut in this order
1. Desk approval mode, 2. reliability page (keep its tests), 3. sorting by rupees, 4. incident note, 5. quality page (keep the report).
Never cut: test hooks, single booking, STOP, masking, takeover, metrics, documents.

## Open questions
- Is the deadline the 26th or the 27th? Which "tool names" must stay exact? Ask the organisers.
- Do the Groq and Gemini free tiers train on what they receive?
- Who can check the Hindi and Tamil messages?
