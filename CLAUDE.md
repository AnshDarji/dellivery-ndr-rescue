# Dellivery NDR Rescue

An agent that chats with customers whose cash-on-delivery delivery failed (an "NDR") and fixes the delivery in the logistics company's system (the "TMS"). Hackathon entry, due 26 December 2026.

`docs/PLAN.md` holds the scoring, the exact test hooks, the stack and the phases. `docs/discovery.md` summarises the client brief. The full brief may be in `.notes/` (private, never commit it). Half the score is a live walkthrough, so the user must be able to explain every line: prefer simple code and explain each piece in a few plain lines.

## Never break these
1. No TMS write without a clear yes to a message that stated exactly what will be written.
2. The agent books once per NDR, ever. Only a desk agent can replace a booking, on purpose, with a reason. The idempotency key is `(tenant, ndr_id, action)` and never includes the body.
3. After STOP: one confirmation, then silence. This holds even when the TMS is down.
4. Customers only receive templates from `messages.py`. A model may work out what a customer meant; it never writes to them.
5. No raw phone number, name or address in model prompts, logs, error messages or git.
6. Never mention refunds, discounts or free delivery.
7. If the outcome of a write is unknown, say it is not confirmed and flag the desk. Never guess "booked".
8. On the live sandbox, write only to NDRs we created ourselves.

## Commands
```bash
python3 -m venv .venv && .venv/bin/pip install -e 'backend[dev]'   # set up
.venv/bin/python scripts/check.py                                   # every check; must pass before a commit
.venv/bin/python scripts/check.py --fast                            # skips the slower mutation check
.venv/bin/python eval/run_eval.py --show                            # score the sample chats and print failures
.venv/bin/python eval/run_messages.py messages_inbox --show          # score single messages; add --llm for the AI's recorded answers
.venv/bin/python eval/whole_chats.py chats_outside --show           # score whole chats by what the courier system holds at the end
.venv/bin/python backend/tests/test_random_rounds.py 1000           # random chats while everything goes wrong, a minute
.venv/bin/python eval/crash_test.py                                 # kill our server three times mid-chat, about a minute
.venv/bin/python eval/report.py                                     # refresh the Tests page and docs/eval-report.md
.venv/bin/python eval/run_live.py --chats 9                         # real TMS, needs a running server and .env
.venv/bin/python eval/load_test.py                                  # speed with 10, 50 and 100 customers, under a minute
(cd frontend && npm ci && npm run build)                            # web pages, served by the backend
```

## Where things are
- `backend/ndr_agent/tms.py`: TMS client. `fake_tms.py`: in-memory TMS used by tests and evals.
- `backend/ndr_agent/understand.py`: message to meaning, in layers; with `spelling.py` (usual words), `when.py` (day and time), `address.py`, `yes.py` (what is a clear yes). `engine.py`: what to do. `messages.py`: what to say.
- `service.py`: saves, leases and retries. `api.py`: web API and the judges' hooks. `worker.py`: polling and reminders.
- `similar.py` with `examples.txt`: reads by example when there is no AI. `digipin.py`: a place as India Post's code.
- `reader.py`: the LLM step. `privacy.py` with `names.txt`: masking. `brands.toml`: rules per brand. `checker.py`: safety checker. `lab.py`: reliability lab.
- `frontend/src`: `Frame.tsx` (the same header, footer and login on every page), `motion.css` with `motion.tsx` (all movement, no library), `Landing.tsx` with `Globe.tsx`, `Road.tsx` and `truck.ts` (the truck that drives as you scroll), `Chat.tsx`, `Phone.tsx` (the call), `Cities.tsx` (Today, Cities, one city, search) with `cities.ts` (the sums and the 312-city sample), `Console.tsx` (orders), `Filter.tsx` (filter and sort above every long list; Orders are filtered on the server, cities in `cities.ts`), `Results.tsx`, `Proof.tsx` (tests), `parts.tsx` (shared), `town.ts` (draws any town from its pincode), `art.ts` (globe, monuments, van), `style.css`.
- The design is approved and final (23 December): white sky to navy, white boxes, the turning globe, serif headlines. Blue, with gold for what you press and what went well; orange only for "failed" or "needs a person". Plain words, no slogans.
- Size: on a laptop everything is 75% (24 December), set in the first lines of `style.css`. Write sizes in px, the build turns them into rem; `PX` in capitals stays, for text inside a drawing. Phones are at 100%.
- Titles (24 December): a title says what the view is for, mostly as the question it answers. What the numbers say goes under it, from one fixed function per view in `summary.ts` (no AI; `cd frontend && npm test`). Never a finding as a title.
- Orders (chosen by the user on 24 December, drawings 1 and 7 with 10) is a work tool: plain light ground, small corners, four key numbers, then one table with what the customer wrote and one button for the next step. A click on a row opens the order on its own page, with arrows to the next one. Its styles stand under `.workspace` in `style.css`.
- Buttons (24 December), all in `controls.css`: gold is the next step, white with a ring is anything else, navy is the choice that is on, underlined goes somewhere, `.careful` stops something. No text under 12 pixels.
- Movement (24 December): everything moves like a parcel on its way. Things arrive from where they were sent, lines are drawn like a route, the truck in the footer follows the mouse. Nothing moves for people who asked their device for less motion.
- Locked on 23 December: the start page keeps its globe with the monuments, exactly as it is. Every other page is calm: one main picture, nothing shown twice, and an element stays only if it answers a question.
- Those other pages must work for any number of cities. No city gets a hand-made picture there: `town.ts` draws it from the pincode, and an unknown pincode gets the pin with a parcel. Invented numbers only on the sample view, always with its banner.
- `docs/PLAN.md`: phases, acceptance checks and cut order. `docs/build-log.md`: what broke and what we changed, newest first.

## How we work
- The free AI plans end at 100 (Groq) and 500 (Gemini) questions a day, and the live site needs them. Test with the recorded answers (`eval/recorded.py`). Never join several accounts to get past a limit (Groq forbids it by name); a spare key is only for a main key that stopped working.
- A new set of messages is scored once before anything is changed, and that number goes into `eval/data/first_try.json`.
- Build features with the `build-slice` skill. Close each phase with the `phase-gate` skill.
- Fix a bug by first writing the test that shows it.
- Every number in a document comes from a command in this repo, with its limits stated next to it.
- Work alone, one step at a time. Do not start subagents or workflows unless the user asks: their token limit is tight. Keep command output short and do not re-read files.
- Work from `docs/PLAN.md`. When time is short, follow its cut order instead of lowering quality.
- Commit small and push after each finished piece: the cloud machine is temporary. The user agreed (22 December) that every finished piece goes to `main` too, once all checks pass. Fast-forward only, never force.

## Talking to the user
Short and simple. They are often on a phone and are not reading code. Explain with an example, not a term. Say plainly what does not work.
