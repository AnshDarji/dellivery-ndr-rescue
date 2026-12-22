# Discovery note: Dellivery NDR Rescue pilot

*Forward-deployed engineer placement, 21–26 Dec 2026. Sources: client brief, kick-off call, 2,000 sandbox NDRs, 300 sample conversations, and a probe of the TMS sandbox (`docs/tms-notes.md`).*

## 1. The problem
About 18% of cash-on-delivery orders fail on the first attempt (an NDR). The 40-person desk calls customers from a spreadsheet and reaches about 35% of them, usually after the courier has already marked the shipment for return. Each return (RTO) costs the brand ₹150–200, and brands are leaving over RTO rates.

## 2. Users and what they need
| User | Needs |
|---|---|
| COD customer (10 brands, 10 cities) | Fix the delivery in a few messages, in their own language; no spam; STOP works |
| NDR desk agent (40, Gurugram) | Stop cold-calling; only handle cases that need a human; take over any chat |
| Fatima, desk lead | Hinglish / Hindi / Tamil handled; abusive customers closed politely; house number + landmark + pincode for address fixes |
| Ritu, head of last-mile ops | RTO down; see what was rescued and the ₹ cost per rescue (≤ ₹10, or a story for finance) |
| Karan, TMS engineer | Don't break the TMS; never double-book a re-attempt; poll because the webhook drops events |
| Brands | Their tone; no promises of refunds, discounts or free delivery |
| Couriers | The right slot and address in the app on the next run; no duplicate runs (they get penalised) |
| Legal | No phone numbers or addresses in third-party AI logs; opted-out customers never messaged again |

## 3. Today's process
Courier marks the NDR → it lands in a spreadsheet → the desk phones the customer (about 35% reached, often too late) → the outcome is typed into the TMS by hand. There's no language routing, no audit trail, and no measure besides the overall RTO rate.

## 4. What the data says
- **Reasons:** not reachable 38% · address issue 23% · asked to come later 13.5% · refused 13.3% (half of those "not ordered") · no cash 12.3%. All are COD.
- **51% are already on their second attempt.** These are the most at risk, so they get priority.
- **31% have no preferred language,** so it has to be detected from the first reply. The rest: Hindi 34%, English 23%, Tamil 13%.
- **Address issues:** pincode mismatch 38%, house number missing 33%, landmark needed 29%.
- **Sample chats:** 61% end in a rescue (re-attempt, address fix, prepaid), 9% in a return, 5% in STOP, and **25% need no TMS write at all** (no reply, abuse, off-topic, discount request). Getting the "do nothing" cases right matters as much as the writes.
- **Every write in the samples comes after a confirmation turn** ("Yes, correct").
- **The TMS double-books** a re-attempt unless the same Idempotency-Key is reused, and fails about 8% of calls with a 500.

## 5. Success metrics
- **North star:** RTO rate on pilot brands down from 31% to below 24% within 4 weeks.
- **Supporting:**
  - re-attempt success above 70%
  - median time to resolve under 2 h
  - first contact within 30 min of the failed attempt
  - reply rate and rescue rate by reason and language
  - ₹ cost per rescued shipment under ₹10
- **Guardrails** (each must hold every time):
  - 0 double-booked re-attempts
  - 0 refund, discount or free-delivery promises
  - 100% of STOPs honoured
  - 0 raw phone numbers or addresses in LLM prompts or logs
- **Attribution:** keep a 20% holdout of NDRs on the old desk process for the first two weeks, and compare RTO between the two groups.

## 6. Scope
**In:**
- All 5 NDR reasons, in 4 languages (Hindi and Tamil replies in their own script)
- WhatsApp-style web chat
- Writes to the TMS: re-attempt, address fix with pincode check, switch to prepaid, return, opt-out; all idempotent
- One reminder, then handoff to the desk
- Ops console with live list, takeover and metrics
- Per-brand tone, allowed actions and languages
- Eval on the 300 sample chats

**Out:**
- Real WhatsApp Business API (needs Meta approval; the channel is pluggable)
- Voice calls
- Creating payment links (the TMS does this)
- Refunds, discounts or cancellations
- Courier app changes
- Address geocoding
- Changing a re-attempt once it's booked (goes to the desk)

## 7. Assumptions and open questions
- **"31% RTO" — of what?** Assumed: of NDR shipments on pilot brands. To confirm with Ritu.
- **"Re-attempt success" needs delivery outcomes,** which the sandbox doesn't have. We measure "re-attempt booked" as a proxy and say so.
- **Slot clock hours are not defined by the TMS,** so the agent never states them.
- **Opt-out scope:** a real rollout blocks the phone number. The sandbox gives every generated NDR the same number, so it blocks per shipment there.
- **The webhook drops events,** so polling is the source of truth and the webhook only speeds things up.

## 8. Risks and mitigations
| Risk | Mitigation |
|---|---|
| Double booking under retries | Idempotency key per NDR + action; at most one booking per NDR; key behaviour verified against the sandbox |
| Wrong date ("kal", "parso", late night) | Code works out dates in IST; the confirmation states weekday + date; nothing is written without a "yes" |
| AI promising discounts or refunds | The AI never writes customer-facing text; fixed templates plus a check for promise words |
| PII reaching third parties | Names, phones, house numbers and pincodes are masked before every LLM call (Groq, and Gemini for Tamil); log redaction |
| Flaky or rate-limited TMS | Retries with backoff, `Retry-After`, per-key limiter, write outbox; an honest "our team will confirm" when the outcome is unclear |
| Tamil or Hindi quality | Native-script templates, reviewed; eval accuracy reported per language |
| "Not ordered" (sometimes a family member ordered it) | Ask once, don't argue, mark for return; tracked as its own metric |
| Unserviceable pincodes | Check the pincode API before writing; two failures go to the desk |
| Cost | LLM used only for understanding; button taps and rules skip it; ₹ per rescue tracked |
