# Dellivery NDR Rescue

When a cash-on-delivery order fails, this agent messages the customer in English, Hinglish, Hindi or Tamil, agrees on a fix, and saves it in the courier system (the TMS). The desk sees every chat, why each decision was made, and can take over.

**The AI understands, code decides, templates speak, and every decision can be explained.**

| | |
|---|---|
| Live link | *not deployed yet* |
| Console login | *added when the link is live* |
| Try it | Open the link, press "Try the chat" and reply any way you like. Then break the courier system with the switch, or stay silent and press "Skip the wait". It is the live agent on a new test order. "See every decision" shows what it did and why. |

## Run it in one command
```bash
docker compose up --build
```
Open http://localhost:8080. Without a `.env` file it uses a built-in copy of the TMS, so no keys are needed. Console login: `ops` / `ops`.

To use the real sandbox, copy `.env.example` to `.env` and fill in `TMS_API_KEY` and `SECRET_KEY`. Groq and Gemini keys are optional: without them the agent asks again when its rules do not understand.

<details><summary>Without Docker, and tests</summary>

```bash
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
| M3 Conversation: 5 failure reasons, 4 languages, confirm, one reminder | Done, 275 whole chats as tests | `engine.py`, `messages.py` |
| M4 Write-back and timeline | Done | Console, "History" and "Courier" |
| M5 Console: filters, chat, takeover, metrics | Done, with ready replies in the customer's language | `/console` |
| M6 Safety: masking, no promises, STOP | Done | `privacy.py`, `checker.py` |
| G1 Eval on the 300 chats | Done | `docs/eval-report.md` |
| G1 Cost per rescue | Built; no real AI cost measured yet | `/results` |
| G2 Settings per brand: tone, actions, languages, calls | Done | `brands.toml` |
| Bonus: Hindi and Tamil script, pincode check | Done | |
| Bonus: call to customers who do not reply | Done in the browser: it rings, speaks and takes key presses. Not connected to a phone company | `Phone.tsx`, "Skip the wait" in the live chat |
| Extra: the Friday report Ritu asked for, ready to send | Done | `/results` |
| Extra: exact place as a DIGIPIN | Done | `digipin.py` |
| Extra: "nobody came" noted for the courier and counted | Done | `/results` |
| AI step on Groq and Gemini | Built and tested with a stand-in; not yet run with real keys | `reader.py` |

## What we measured
Numbers and their limits are in [`docs/eval-report.md`](docs/eval-report.md), made by `eval/report.py`.
- **With 30% of TMS calls failing, a simple agent sent the courier twice for 17 of 100 customers. Ours: 0.** Try it on the Tests page (`/proof`).
- 300 of 300 sample chats end correctly. They reuse a few sentences and we built our rules from them, so this proves the flow, not our understanding of real people.
- On 105 new, messy messages the agent understood 37 the day before. Now 77 are right, and nothing it misreads is saved without a yes.
- We killed our own server three times during 60 chats: 60 ended with the right booking, nobody was booked twice (`eval/crash_test.py`).
- A checker visits 6,670 conversation states and finds no broken safety rule.

## Test hooks for the judges
On when `EVAL_HOOKS_ENABLED=true`. Paths and shapes are exactly as in the brief.
```bash
curl -X POST $URL/api/eval/conversations -H 'Content-Type: application/json' -d '{"awb":"...","tms_api_key":"..."}'
curl -X POST $URL/api/eval/conversations/$ID/messages -H 'Content-Type: application/json' -d '{"text":"kal subah bhej do"}'
```

## AI usage log
| Where | How AI was used | How it was checked |
|---|---|---|
| Code, tests and documents | Written with Claude Code, in small steps, from decisions made by the author | 700+ automatic tests, 19 planted bugs the tests must catch, runs on the real sandbox |
| Reply templates | Drafted with Claude in four languages | Same fields in every language, no promise words. A native Hindi and Tamil check is still open |
| Inside the product | Reads messages the rules do not understand, and picks from a fixed list | Sees masked text only; cannot say yes for a customer; the confirmation question catches misreadings |
| Not used on purpose | Writing to customers, working out dates, deciding what is a yes, writing to the TMS | These must be right every time, so plain code does them |

More: [`ARCHITECTURE.md`](ARCHITECTURE.md) · [`docs/build-log.md`](docs/build-log.md) (what broke) · [`docs/tms-notes.md`](docs/tms-notes.md) (how the TMS really behaves)

All drawings on the site are our own, made in `frontend/src/art.ts`. Fonts: Newsreader, Wix Madefor and Anek, under the SIL Open Font License.
