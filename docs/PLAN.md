# Plan to 26 December

**Story:** a delivery rescue agent that can prove it never books twice, never promises money and never ignores STOP, even while the systems around it fail.

Working deadline: **Saturday 26 December, 23:59 IST**. The submission form and its questions page say Sunday 27 December, 23:59 IST (seen on 23 December); an older rules page says the 26th. We submit on the 26th and keep the 27th as a reserve.

## How it is scored
Half is the project: automated tests on our live link, 100 points plus up to 30 bonus, capped at 100. Half is a 20-minute AI walkthrough of the code, one attempt. **A mandatory item counts only if it works on the live link.**

| Area | Points | Where we are |
|---|---|---|
| Discovery note (max 2 pages) | 10 | Done, two pages |
| TMS integration | 15 | Done, run on the live sandbox |
| Conversation agent, hidden chats | 20 | Rules, AI and examples; scores with their limits are in `docs/eval-report.md` |
| Write-back and timeline | 15 | Done |
| Ops console | 15 | Done |
| Safety | 10 | Done |
| Engineering: deployment, docs, tests | 15 | Done, live since 23 December |
| Bonus | +30 | Hindi and Tamil script, pincode check and phone call built; they count only on the live link |

**Test hooks, exact shapes, switched on by `EVAL_HOOKS_ENABLED`:**
- `POST /api/eval/conversations` `{"awb","tms_api_key"}` returns `{"conversation_id","messages":[{"text"}]}`
- `POST /api/eval/conversations/{id}/messages` `{"text"}` returns `{"messages":[{"text"}]}` only after any TMS write has finished

## Problems found in review
Fixed on 22 December, each with a test in `backend/tests/test_review_fixes.py`: a "yes" to a reminder returning the order, no answer to late replies, STOP lost when the TMS is down, reminders at night, refusing same-day slots too early, an old booking confirmed as a new one, pincodes in HTTP logs, wrong dates. The agent now also books the delivery after an address fix.

## Status on 23 December, morning
Working locally, in Docker and on the real TMS sandbox: backend, test hooks, polling, chat, console, metrics, tests page, safety checker, desk correction, brand rules. Added in the night: twice as many real messages understood, a yes heard in all its forms, "nobody came", the exact place, a phone call after silence, ready replies for the team, and a server that survives being killed.

Added in the day: nine wrong readings fixed (a denied cancel, OTPs, an empty "ok"), requests for the rider, "did your parcel come?", and pages for any number of cities with a marked 312-city sample.

Left:
1. Live link: **done on 23 December**, in Sydney. AWS does not allow CloudFront on this account until it is verified, so the server has its own certificate.
2. AI step with real keys: **done on 23 December**, scores are in `docs/eval-report.md`.
3. Sunday inside the window: refused with `SUNDAY`, measured on 24 December.
4. A Hindi and a Tamil speaker reading the templates.
5. `final-review` before submitting, and walkthrough practice.

**Freeze:** chat and replies on 24 December at night, every feature on 25 December at 15:00, submit on 26 December by 18:00.

## What makes it stand out
One line: *the LLM understands, code decides, templates speak, and every decision can be explained.*
1. **Explain any shipment.** Each step is stored: what the customer said (masked), what we understood, the rule used, the yes, the TMS write. This is also our answer to the walkthrough's "wrong reschedule" role-play, with a safe correction by the desk.
2. **Proof, not claims.** A reliability page runs chats while the TMS fails and shows double bookings. A checker tests the safety rules in every state it can reach. A quality page shows scores per language.
3. **A console about money.** Handovers sorted by rupees at risk, with a short note on each. Cost per rescue against the ₹10 limit.
4. **Ready for a real rollout.** 20% holdout group, and settings per brand.

## Stack
FastAPI, React with TypeScript (Vite), Postgres, one Docker image. AWS EC2 with its own certificate. AI: Groq for English, Hindi and Hinglish, Gemini for Tamil, always behind masking. Tamil typed in English letters goes to Gemini too. Models are chosen by our eval. No agent framework, queue or websockets.

## Phases
Each phase ends with the `phase-gate` skill.

**23 December: live link and correct outcomes**
- FastAPI, Postgres, the two test hooks, stored steps and writes. **Deploy the same day**, then keep deploying.
- Masking and the LLM step for messages the rules do not understand.
- *Accept:* both hooks work on the public HTTPS link. A lost TMS response still gives exactly one write. Restarting the server mid-chat loses nothing. No phone number or address reaches a model or a log.

**24 December: the desk can run it**
- Polling, reminder and handover (no webhook: see ARCHITECTURE.md). Customer chat. Console: list, filters, conversation with its steps, takeover, metrics. Check the Sunday rule on the sandbox.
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
- Which "tool names" must stay exact? For this task the official page names only the two test addresses, and we keep those.
- Do the Groq and Gemini free tiers train on what they receive?
- Who can check the Hindi and Tamil messages?
