# Architecture

One Python process, one Postgres database, one web page bundle. It has to be right when other systems fail, and small enough to explain in twenty minutes.

```mermaid
flowchart LR
  TMS[(Dellivery TMS)]
  subgraph app[One container]
    Worker[worker.py<br/>feed every 5 min, reminders]
    API[api.py<br/>chat, console, test hooks]
    Service[service.py<br/>save, lease, retry]
    Engine[engine.py<br/>decides]
    Rules[understand.py<br/>rules read first]
    Reader[reader.py<br/>AI reads the rest]
    Words[messages.py<br/>fixed templates]
    Client[tms.py<br/>rate limit, retries, keys]
  end
  Customer([Customer]) <--> API
  Desk([Desk]) <--> API
  TMS -- feed --> Worker --> Service
  API --> Service --> Engine
  Engine --> Rules
  Engine -- masked text --> Reader --> LLM[Groq / Gemini]
  Engine --> Words
  Engine -- after a clear yes --> Client --> TMS
  Service <--> DB[(Postgres)]
```

## The life of one message
1. The message is saved as "not handled".
2. A worker takes a **lease** on the conversation, so two never work on it at once.
3. Rules read it. Only if they cannot, the AI reads a **masked** copy and picks a meaning from a fixed list.
4. The engine decides. Before any write it asks a question that states exactly what will be saved.
5. After a clear yes, the TMS client writes with a fixed **idempotency key**.
6. The new state, the replies, the steps and "handled" are saved in **one transaction**.

If the server dies anywhere in between, the lease runs out and the message is run again. That is safe because of step 5.

## Never booking twice
The TMS gives the same answer to a repeated `Idempotency-Key` and books again for a new one. We measured this before writing the client.
- **Key = hash of (TMS account, NDR, action).** The date is left out on purpose: even a bug that changes the date cannot create a second booking.
- **Lost answer:** repeat with the same key, then read the shipment. Still unclear: the customer hears "not confirmed yet", the desk is told, and we keep checking.
- **Replayed old answer:** a second chat about the same shipment gets the *first* booking back. We compare it with what was asked and never confirm the wrong date.
- **Desk correction:** a person can replace a wrong booking on purpose. It gets its own key, needs a reason and is kept on record.

`checker.py` visits every state it can reach within three steps, including a TMS that is down or loses answers, and tests these rules in each one.

## Data
| Table | Holds |
|---|---|
| `tenants` | One TMS key each, encrypted. The judges' keys are separate tenants |
| `ndrs` | Failed deliveries. Phone as a fingerprint plus two digits; name and street encrypted |
| `conversations` | The engine's state as JSON, copies of fields to filter on, the lease, when to look again |
| `messages` | What was said, whether it is handled, which message it answers |
| `events` | Every step: what was understood and by whom, what the AI saw, what was written. No personal data |
| `tms_writes` | One row per idempotency key, saved before the call, so it survives a crash |
| `optouts` | People who said STOP. Checked before any first message, whatever the TMS says |
| `llm_calls` | Model, tokens, rupees, time |

## Privacy
- Before an AI call we mask names, numbers, places, links and what we know about this customer. While an address is being given, the AI is not used at all.
- Logs pass a filter that removes long numbers and keys. The console shows two digits of the phone.
- **Limit:** masking free text is never perfect. Google may use text sent to Gemini's free tier to improve its products, so a real rollout needs the paid tier.

## Trade-offs
| Choice | Instead of | Why, and what it costs |
|---|---|---|
| Rules first, AI second | AI for everything | Cheaper, faster, testable, private. Costs work per language |
| Fixed reply templates | AI-written replies | A promise of money is impossible, not just unlikely. Replies sound less personal |
| State as JSON in one row | A column per field | The engine stays plain Python that tests can run without a database. Harder to query, so key fields are copied |
| Lease in the database | A queue | One system less. Handles thousands of chats, not millions |
| One process | Several | Customers and polling share one rate limit. More processes would need that limit in the database |
| Polling every 5 minutes, webhook as a hint | Trusting the webhook | The TMS team says it drops events. Costs about 40 calls per sweep; 10 of 28 calls a minute stay free for customers |
| Pages refresh every 4 seconds | Websockets | Much simpler; slightly slower |
| STOP covers one shipment in the sandbox | The phone number | Test orders all share one phone. `OPTOUT_SCOPE=phone` is for a real rollout |

## What we would do next
Real WhatsApp, a rate limit shared between processes, delivery results from the courier (the TMS does not report them, so today "rescued" means "agreed and booked"), and a voice call when nobody replies.
