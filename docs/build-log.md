# Build log

What broke or surprised us, why, and what we changed. Newest first.

## 21 Dec — Probing the TMS sandbox before writing the client
**What we did:** wrote `scripts/probe_tms.py` (standard library only) and ran ~80 real calls against our own sandbox tenant, writing only to NDRs we created. Raw results live in `scripts/probe_output/` (gitignored); the summary is in `docs/tms-notes.md`.

**Findings that changed the design:**
1. **Double booking is real.** A re-attempt sent with a new key, or with no key, adds a second `REATTEMPT_SCHEDULED` event. Only a repeated key is deduplicated, and the TMS ignores the body when it replays.
   → Idempotency key = hash of `(tenant, ndr_id, action)`, *not* the payload. One NDR can never get two re-attempts from us, even if a bug changes the payload on retry. A 422 doesn't use up the key, so a corrected write still goes through.
2. **Opt-out can't be "block this phone number" in the sandbox.** Every generated test NDR has the same phone number. One STOP would silence all later test conversations, including the graders'.
   → `OPTOUT_SCOPE` setting: `shipment` (TMS `opted_out` flag plus our record) on the sandbox deployment, `phone` for a real rollout. Trade-off written up in ARCHITECTURE.md.
3. **The courier remark is unreliable on generated NDRs** (always "Phone switched off…").
   → The opener is chosen from `reason_code`. The remark only refines the address question when it actually mentions address, house number, landmark or pincode.
4. **Today counts as a valid re-attempt date** (window is today to +3).
5. **5xx are frequent (~8%) but fast; 429 gives `Retry-After: 48`.** A synchronous `/messages` call could stall about 48 s if the key is exhausted.
   → Keep TMS calls per customer message to a minimum: cache the NDR, check pincodes only when an address is given, and re-read the shipment only when a write's outcome is unclear.
6. **Prepaid switch returns a payment link.** The agent can share that link, because it comes from the TMS and isn't a promise.
