# Dellivery NDR Rescue

When a cash-on-delivery order fails, this agent messages the customer in English, Hinglish, Hindi or Tamil, agrees on a fix, and saves it in the courier system (the TMS). After the promised time it asks one more thing: did your parcel come? The desk sees every chat, why each decision was made, and can take over.

**The AI understands, code decides, templates speak, and every decision can be explained.**

**The problem.** A courier system sometimes saves a booking but the answer never arrives. Simple software tries again and sends a second van. A customer told "booked" when nothing was saved waits at home for nobody.

**What this agent promises, and how it is checked:**
- **One booking.** With 30% of courier calls failing, a simple agent sent a second van to 17 of 100 customers. Ours: 0 (`/proof`, runs live).
- **The agent writes nothing without a clear yes** to a message that said exactly what will be written.
- **STOP means stop**, also while the courier system is down.
- **Nothing lost when our server dies:** killed 3 times during 60 chats, 60 ended right (`eval/crash_test.py`). 4,000 random rounds of failures broke no promise.
- **No invented promises.** The agent only ever sends fixed sentences, so the AI cannot offer money.

| | |
|---|---|
| Live link | https://15-134-193-137.sslip.io |
| Console login | `ops` / `caa965b60f`, only for this demo: it holds test orders, no real people |

| | |
|---|---|
| ![First page](docs/images/start.jpg) | ![The chat, and the courier system's own record](docs/images/chat.jpg) |
| ![Today: every city and what to do first](docs/images/today.jpg) | ![One order: what we promised, what the customer says, the courier's record](docs/images/orders.jpg) |
| ![The same pages with 312 cities, sample numbers](docs/images/cities.jpg) | ![What happens when the courier system fails](docs/images/tests.jpg) |

## A two-minute tour
Each chat is the live agent on a new test order. Bonus items are marked with ★.
1. **Break it.** On the first page, switch on "Break the courier system", start a chat, write "kal subah bhej do", then "haan". The courier system's answer gets lost twice, and its own record still shows one booking.
2. ★ **Say nothing.** Start again and press "Skip the wait" twice: first a reminder, then the phone rings. Press 1, then 1.
3. ★ **Complain in Hindi or Tamil script.** Write "कोई आया ही नहीं, मैं घर पर था" or "யாரும் வரவில்லை". It answers in the same script and asks for a new day, and the courier gets a note that nobody came.
4. ★ **Send a wrong pincode.** Choose "The delivery failed because: address problem" and write "Flat 12, Rose Street, near City Mall, 999999". It asks the courier system first and says that nobody delivers there. "411021" works.
5. **Break a promise.** Book again with "tomorrow morning, call me before coming", then press "Jump ahead" and answer "Nobody came". Press "See it as the team": both sides are next to each other, and the rider's note holds the request.
6. **See why.** "See every decision" shows what it understood and which rule decided.
7. **Break the rule yourself.** On an order, press "Reply to the customer" (that also takes the chat over) and offer 10% off. It is not sent, and you get a sentence you may send, in the customer's language.
8. **Be the desk.** "Today" has the most urgent order on top: the broken promise from step 5. "Results" has the Friday report. On an order, "Summary" shows the rules of its brand, for example that Lenskart Lite has phone calls switched off. "See it with 312 cities" shows the same pages with invented numbers.

## Run it in one command
```bash
docker compose up --build
```
Open http://localhost:8080. Without a `.env` file it uses a built-in copy of the TMS, so no keys are needed. Console login: `ops` / `ops`.

To use the real sandbox, copy `.env.example` to `.env` and fill in `TMS_API_KEY` and `SECRET_KEY`. Groq and Gemini keys are optional: without them, what the rules miss is compared with our own examples on the server.

<details><summary>Without Docker, and tests</summary>

```bash
# needs Python 3.11 or newer and Node 20 or newer
python3 -m venv .venv && .venv/bin/pip install -e 'backend[dev]'
(cd frontend && npm ci && npm run build)
.venv/bin/uvicorn ndr_agent.api:create_app --factory      # http://localhost:8000
.venv/bin/python scripts/check.py                         # lint, tests, evals, planted bugs
.venv/bin/python eval/run_live.py --chats 9               # real chats through the test hooks, real TMS
```
Deploy to AWS: `scripts/deploy_aws.sh`, run from AWS CloudShell in the region of your account (ours is Sydney, `ap-southeast-2`).
</details>

## What works
| Requirement | Status | Where to look |
|---|---|---|
| M1 Discovery note | Done | `docs/discovery.md` |
| M2 TMS client: retries, rate limit, pagination, no double booking | Done | `tms.py`, `tests/test_tms.py` |
| M3 Conversation: 5 failure reasons, 4 languages, confirm, one reminder | Done, 411 whole chats and 610 single answers as tests | `engine.py`, `messages.py` |
| M4 Write-back and timeline | Done | Console, "History" and "Courier" |
| M5 Console: filters, chat, takeover, metrics | Done, with ready replies in the customer's language | `/today`, `/cities`, `/console` |
| M6 Safety: masking, no promises, STOP | Done | `privacy.py`, `checker.py` |
| G1 Eval on the 300 chats | Done | `docs/eval-report.md` |
| G1 Cost per rescued order | Done. ₹1.21 with real WhatsApp and call prices if customers answer as in the 300 samples, ₹15 if only 35% answer; almost all of that is the phone calls. The AI is less than 1 paisa: the 300 chats need 21 questions at 3 paise. The live site shows what it really spent | [`docs/eval-report.md`](docs/eval-report.md), `/results` |
| G2 Settings per brand: tone, actions, languages, calls | Done | `brands.toml`; on every order under "Summary" |
| Bonus: Hindi and Tamil script | Done | Tour, step 3 |
| Bonus: pincode check with the courier system | Done, before any address is saved | Tour, step 4; `engine.py`, `_continue_address` |
| Bonus: call to customers who do not reply | Done in the browser: it rings, speaks and takes key presses. Not connected to a phone company | `Phone.tsx`, "Skip the wait" in the live chat |
| Extra: the customer can change the language in the middle of the chat | Done; the open question comes again in the new language | `engine.py`, `speak` |
| Extra: Orders shows who is over the 2-hour goal, what the customer wrote last, and the next step as one button | Done | `/console`, `Console.tsx` |
| Extra: filter and sort on Orders and Cities; every choice shows its number, and the link keeps what is picked | Done | `Filter.tsx`, `api.py` (`filter_choices`) |
| Extra: one switch pauses the whole agent; STOP still works | Done | `/today`, `service.py`, `pause` |
| Extra: the team cannot promise money either: "10% off" typed by a person is not sent | Done | Orders, "Reply to the customer"; `messages.py`, `promises_money` |
| Extra: the Friday report Ritu asked for, ready to send | Done | `/results` |
| Extra: "did your parcel come?", asked once after the promised time | Done in this web chat; not in the judges' hooks | `engine.py`, `visit_due` |
| Extra: "call before coming", "leave it with a neighbour" reach the rider | Done, read back before the yes | `messages.py`, `courier_note` |
| Extra: pages that work for any number of cities | Done; each town is drawn from its pincode | `town.ts`, `Cities.tsx` |
| Extra: exact place as a DIGIPIN | Done | `digipin.py` |
| Extra: "nobody came" noted for the courier and counted | Done | `/results` |
| AI step on Groq and Gemini: reads what the rules cannot, and gives a second opinion when somebody changes their mind, names several days or writes a lot; if one company refuses, the other is asked, then our own examples. The 300 sample chats need 21 questions | Done, live | `reader.py` |

## What we measured
Numbers and their limits are in [`docs/eval-report.md`](docs/eval-report.md), made by `eval/report.py --llm`.
- **With 30% of TMS calls failing, a simple agent sent the courier twice for 17 of 100 customers. Ours: 0.** Try it on the Tests page (`/proof`).
- 300 of 300 sample chats end correctly. They reuse a few sentences and we built our rules from them, so this proves the flow, not our understanding of real people.
- **120 new messages by writers who had never seen our work, run once: 92 right with our rules alone, 101 with the AI**. The version of the same morning got 76. We fixed the causes, and now all 120 are right, which only shows that the fixes work.
- **60 whole chats by an outside AI that had read our code and was told to break us: 57 ended right on the first try**, with our rules alone. The three causes are fixed (`eval/whole_chats.py`).
- 585 everyday answers to our own questions, such as "later", "kitne baje?" or "I will pay cash", in five ways of writing: 302 got the right next sentence without the AI, now all do, and 25 more were added (`tests/test_answers.py`). We wrote these ourselves.
- We killed our own server three times during 60 chats: 60 ended with the right booking, nobody was booked twice (`eval/crash_test.py`).
- 4,000 random rounds mix all of it: our server dies, answers get lost, the team pauses the agent or takes over, a second chat is open. No broken promise. On the last day we made this check stricter: a yes must answer our own question, one the customer could already read. The version before broke that in 11 of 400 rounds (`tests/test_random_rounds.py`).
- Four AI reviewers attacked a frozen copy with 435 messages: 322 were read right, and 30 of the misses were harmful (silence or a return nobody asked for, or a STOP not heard). Each kind became a test, and none is left (`tests/test_reviewers.py`). All sets and first tries are in the report.
- 29 trick messages in four languages, each at three moments of a chat: nothing saved, promised or told. Even an AI that is fooled completely cannot book, change or promise anything; the most it could do is stop our messages to that same customer (`tests/test_attacks.py`).
- With 100 customers at once, 95% of answers came within 3 to 5 seconds in our runs, on two test machines without the AI step (`eval/load_test.py`).
- 32,000 random chats: no crash, nothing saved without a yes (`RANDOM_CHATS=4000 pytest tests/test_never_stuck.py`). A short version runs with every change.
- A checker visits 16,123 conversation states and finds no broken safety rule.

## Test hooks for the judges
On when `EVAL_HOOKS_ENABLED=true`. Paths and shapes are exactly as in the brief.
```bash
curl -X POST $URL/api/eval/conversations -H 'Content-Type: application/json' -d '{"awb":"...","tms_api_key":"..."}'
curl -X POST $URL/api/eval/conversations/$ID/messages -H 'Content-Type: application/json' -d '{"text":"kal subah bhej do"}'
```

## AI usage log
| Where | How AI was used | How it was checked |
|---|---|---|
| Code, tests and documents | Written with Claude Code, in small steps, from decisions made by the author | 2,800+ automatic tests, 58 planted bugs the tests must catch, runs on the real sandbox |
| Reply templates | Drafted with Claude in four languages, then reviewed line by line by Gemini: 70 sentences changed | Same fields in every language, no promise words. No native Hindi or Tamil speaker has checked them yet |
| Inside the product | Reads messages the rules do not understand, and picks from a fixed list | Sees masked text only; cannot say yes for a customer; the confirmation question catches misreadings |
| Not used on purpose | Writing to customers, working out dates, deciding what is a yes, writing to the TMS | These must be right every time, so plain code does them |

More: [`ARCHITECTURE.md`](ARCHITECTURE.md) · [`docs/RELEASE.md`](docs/RELEASE.md) (ready or not, and why) · [`docs/build-log.md`](docs/build-log.md) (what broke) · [`docs/tms-notes.md`](docs/tms-notes.md) (how the TMS really behaves)

All drawings on the site are our own, made in `frontend/src/art.ts` and `town.ts`. The monuments on the first page are drawn by hand in code; every other town is drawn from its pincode. Fonts: Newsreader, Wix Madefor and Anek, under the SIL Open Font License.
