# TMS sandbox — observed behaviour

Measured on 21 Dec 2026 with `scripts/probe_tms.py` against our own sandbox tenant. The docs are thin; this is what the API actually does.

## Reads
| Call | Observed |
|---|---|
| `GET /v1/ndr?status=open&page=N&per_page=50` | `{data:[...], page, per_page, total, next_page}`; `next_page` is an int, `null` on the last page; a page past the end returns `data: []` |
| `GET /v1/ndr?awb=X` | same envelope, one item; item gains `status: "closed"` once resolved (seen after RTO) |
| `GET /v1/shipments/{awb}` | `{awb, brand, status, payment_mode, cod_amount, address, next_attempt, opted_out, timeline:[{at, event, detail}], payment_link?}`; unknown AWB → `404 NOT_FOUND` |
| `GET /v1/pincodes/{pin}` | `{pincode, valid, serviceable}` — e.g. `40002` → valid false; `999999` → valid true, serviceable false |

**Which pincodes are served** (72 tried on 23 December): only those of the ten cities in the feed (first digits 110, 226, 302, 400, 411, 500, 560, 600, 641, 800), and there only the ones ending in 010 to 099. So `411021` works and the well-known `411001` or `110001` do not. Our own copy of the TMS refuses only `999999`.

Shipment statuses seen: `NDR`, `REATTEMPT_SCHEDULED`, `RTO_CONFIRMED`. Payment mode after prepaid switch: `PREPAID_PENDING`.
Timeline events seen: `DELIVERY_FAILED`, `REATTEMPT_SCHEDULED`, `ADDRESS_UPDATED`, `PAYMENT_LINK_SENT` (detail = link), `RTO_CONFIRMED`, `CUSTOMER_OPTED_OUT`.

## Writes
| Call | Success | Rejections seen |
|---|---|---|
| `POST .../reattempt` | 200, status `REATTEMPT_SCHEDULED`, `next_attempt` set | `422 BAD_DATE` ("date must be between <today> and <today+3>" — **today is allowed**), `422 BAD_SLOT` |
| `POST .../address` | 200, status stays `NDR` (no re-attempt is booked) | `422 BAD_PINCODE` (not 6 digits), `422 NOT_SERVICEABLE` |
| `POST .../payment-mode` | 200, `payment_link` returned | — |
| `POST .../rto` | 200, status `RTO_CONFIRMED`, NDR becomes `closed` | — |
| `POST .../opt-out` | 200, `opted_out: true` | any later write → `409 OPTED_OUT` (checked for all four kinds) |

**Checked again on 23 Dec 2026**, on deliveries we created ourselves:
- A re-attempt works after an address update, and the NDR then becomes `closed`.
- Every write answers with `{awb, status, next_attempt, address, payment_mode, payment_link, opted_out}`, and each of the five shows its own change. Address text comes back exactly as sent. The note of a re-attempt stands word for word in the timeline.
- `next_attempt` is `{"date": "2026-12-24", "slot": "morning"}`. A replay with another slot still returns the first one.
- Errors look like `{"error": {"code": "BAD_DATE", "message": "..."}}`.
- Sunday 27 Dec is refused. On the 23rd because it was outside the window (`BAD_DATE`), and on the 24th, inside the window, with its own error: `SUNDAY`, "No deliveries on Sunday".
- The window moves at midnight in India, not in London: one minute after it, the 23rd was refused.

## Idempotency (the important part)
- Same `Idempotency-Key` again → original response replayed, header `Idempotent-Replay: true`, **no new timeline event**.
- Same key with a *different* body → still the original response replayed (the key wins, body ignored).
- New key, or no key → **a second `REATTEMPT_SCHEDULED` event** and `next_attempt` overwritten. This is the double booking couriers get penalised for.
- A rejected write (422) does **not** use up its key: the corrected request with the same key succeeds.

→ Our key is derived from `(tenant, ndr_id, action)` only, so each NDR can get at most one successful write per action, however many retries or bugs happen.

**Measured on 23 Dec 2026**, on two deliveries we created ourselves: a booking after a confirmed return is accepted, and so is a return after a booking. The last write wins, and the old date stays in `next_attempt`. So an old booking date proves nothing without the status.

## Errors and limits
- Random `500 INTERNAL "Upstream timeout"`: 3 of 39 calls (~8%), returned fast (~150 ms). A retry succeeded each time.
- Rate limit: the 31st call inside a minute → `429 RATE_LIMITED`, `Retry-After: 48` (seconds). No rate-limit headers on normal responses.
- Latency: under ~250 ms for every call.

## Sandbox quirks that affect our design
- `POST /v1/sandbox/ndr` accepts `language: "hinglish"` → `preferred_language: "hinglish"`.
- Every generated NDR reuses the same customer template: same phone number, address and brand (Wakefit). The `courier_remark` is always "Phone switched off, no answer at door", whatever the `reason_code`.
  - The opener must be driven by `reason_code`, not the remark.
  - A global "block this phone number" opt-out list would silence every later test NDR after one STOP. So opt-out is enforced per shipment in the sandbox; see `docs/build-log.md`.
