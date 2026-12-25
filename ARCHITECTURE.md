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
    Rules[understand.py, when.py, yes.py<br/>rules read first]
    Reader[reader.py<br/>AI reads the rest]
    Similar[similar.py<br/>our examples, if no AI]
    Words[messages.py<br/>fixed templates]
    Client[tms.py<br/>rate limit, retries, keys]
  end
  Customer([Customer]) <--> API
  Desk([Desk]) <--> API
  TMS -- feed --> Worker --> Service
  API --> Service --> Engine
  Engine --> Rules
  Engine -- masked text --> Reader --> LLM[Groq / Gemini]
  Reader -. no answer .-> Similar
  Engine --> Words
  Engine -- after a clear yes --> Client --> TMS
  Service <--> DB[(Postgres)]
```

## The life of one message
1. The message is saved as "not handled".
2. A worker takes a **lease** on the conversation, so two never work on it at once.
3. Rules read it, in layers. If they cannot, or if the customer changes their mind, names several days or writes a lot, the AI reads a **masked** copy and picks a meaning from a fixed list. For such a message the AI says what is wanted, the rules add dates and requests for the rider. A yes, money and an address are never the AI's to decide, and it can only read a STOP out of a message with a "no" or "enough" in it. If one company refuses, the other is asked. A spare key takes over when a main key is deleted or expires, but never to get past a daily limit: the companies count per account. Without a key, or when the AI fails, `similar.py` looks for the most alike of about 500 examples on our own server.
4. The engine decides. Before any write it asks a question that states exactly what will be saved.
5. After a clear yes, the TMS client writes with a fixed **idempotency key**.
6. The new state, the replies, the steps and "handled" are saved in **one transaction**.

If the server dies anywhere in between, the restarted one frees the old leases at once and the message is run again. That is safe because of step 5. `eval/crash_test.py` kills the server three times during 60 chats: all 60 end exactly right.

## Never booking twice
The TMS gives the same answer to a repeated `Idempotency-Key` and books again for a new one. We measured this before writing the client.
- **Key = hash of (TMS account, NDR, action).** The date is left out on purpose: even a bug that changes the date cannot create a second booking.
- **Lost answer:** repeat with the same key, then read the shipment. Still unclear: the customer hears "not confirmed yet", the desk is told, and we keep checking. If the customer changes their mind meanwhile, we send nothing more and only look: if the first wish was saved, the team changes it; if not, we start over.
- **Somebody else was faster:** just before a booking we take one quick look at the courier's record. If the team has booked another time there, nothing is written and a person decides. While the courier is busy we skip this look, so nobody waits for it.
- **Replayed old answer:** a second chat about the same shipment gets the *first* booking back. We compare it with what was asked and never confirm the wrong date.
- **Desk correction:** a person can replace a wrong booking on purpose. It gets its own key, needs a reason and is kept on record.

`checker.py` visits every state it can reach within three steps, including a TMS that is down or loses answers, and tests these rules in each one.

## The pause switch
On a bad day one person can stop the agent for all our orders: no messages, calls or bookings. Customers' messages wait in the table and are handled when the pause ends, or a person takes the chat over. STOP is always handled. A write that has started is finished, because breaking it off would leave us not knowing if it was saved. On the public test site a pause ends after 15 minutes, and the judges' test chats go on.

## How the rules read a message
Most mistakes came from finding a word and not asking what it belongs to: "stop the return" became a STOP, "no need to call" a refusal. So:
1. `spelling.py` turns quick typing into the usual words: "nalaikku", "naalaki" → "naalai"; "varadheenga" → "vara vendam". Only for reading, an address stays as typed.
2. `understand.py` works in layers, and each one takes out what it understood. After "no need to call" is taken out, no "no" is left that could turn down the parcel.
3. `when.py` gives every day and time a verdict from the words around it: wanted, refused, past or just a fact ("I am back on Thursday"). One day left is the answer; several, and we ask.
4. `address.py` finds house, landmark and pincode. "4th floor" is added to the flat we already have. `yes.py` decides what is a clear yes.
5. A fair question is no mistake of the customer. "How much?", "what time?" and "may I open it first?" each have one honest sentence (`QUESTIONS` in `understand.py`), and then our own question comes again.

## What counts as a yes
A wrong yes books a delivery nobody wanted, so this is plain code, never the AI.
- A clear yes-word and nothing else that matters: "haan ji", "perfect", "👍". What does not matter depends on the question: "ok, send it" agrees to a delivery.
- Or "do it" to exactly our question: "bhej do" to a delivery, "cancel it" to a return.
- Or a yes that repeats exactly what we asked: "Yes, please send it back." Next to it only words from a short list of harmless ones may stand. Any other word, another day, time or address, or a question mark, and we ask again. So a sentence we do not understand can never book: "yes, don't come", "yes, next week".
- **A return cannot be undone, so there only plain words may stand next to the yes.** After "yes, I will take it" or "yes, the parcel please" we ask again.
- **A yes counts only for a question they could read when they wrote it** (`_read_instead` in `service.py`). If a person of the team wrote after our question, the yes may be for them, so we ask again; for a return we start over with "do you still want your order?". If they typed "yes" before our question was sent, it waits for the next yes.
- "Yes, and come tomorrow evening" agrees to an address. The day is what we ask about next.

## When nobody replies
One reminder after 30 minutes. An hour later the team gets the order, and the agent makes **one** phone call, by day only, never after STOP. The call speaks the same fixed templates with the voice of the customer's own device, and every key sends an ordinary reply through the same path as the chat. So a call can do nothing a chat cannot. Today it rings in the open web page; a phone company would be one more channel.

## After the booking, and pages for every city
**After the booking.** When the promised time is over, `tick` asks once whether the parcel came (`engine.py`, `visit_due`): by day only, never after STOP, not in the judges' chats. "No" becomes `promise_broken`, which the desk list puts on top, and it is no longer counted as a rescue. An unclear answer goes to a person.

**Notes for the rider.** Three requests (call first, neighbour, guard) are read as codes, repeated in the question, and written as our own fixed words (`courier_note`). The customer's own words never travel, because they can hold a name or a number.

**Pages for any number of cities.** `metrics.overview` adds up every order by city. Fewer than 5 answers are shown as a count. Outside the first page each town is drawn from its pincode (`frontend/src/town.ts`). The 312-city sample is made in the browser and never saved.

## An exact place
`digipin.py` turns the phone's position into India Post's DIGIPIN, about 4 by 4 metres, with their published method. It travels as an ordinary message, is confirmed like any address, and is saved in the landmark, the only free text the TMS has. Places the phone is unsure about (over 100 metres) are refused. Masked before any AI call.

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
| `pauses` | When the agent was stopped, and until when |

Every fifth order from the courier's list is left to the team (`holdout`), so the agent can be compared with people. Orders older than the contact window after an outage stay with the team too.

## Privacy
- Before an AI call we hide names (a list of 900 common Indian names, and every word with a capital letter that we do not know), numbers, also spoken ones, places, links and what we know about this customer. While an address is being given, or when somebody describes their home, the AI is not used at all.
- Logs pass a filter that removes long numbers and keys. The console shows two digits of the phone.
- **Limit:** masking free text is never perfect. Google may use text sent to Gemini's free tier to improve its products, so a real rollout needs the paid tier.

## Trade-offs
| Choice | Instead of | Why, and what it costs |
|---|---|---|
| Rules first, AI second | AI for everything | Cheaper, faster, testable, private. Costs work per language |
| Fixed reply templates | AI-written replies | A promise of money is impossible, not just unlikely. Replies sound less personal |
| State as JSON in one row | A column per field | The engine stays plain Python that tests can run without a database. Harder to query, so key fields are copied |
| Lease in the database | A queue | One system less. Handles thousands of chats, not millions |
| Requests that wait in threads (up to 400) | Async code everywhere | Plain code that is easy to read and test. A waiting thread costs almost nothing at this size |
| One process | Several | Customers and polling share one rate limit. More processes would need that limit in the database |
| Reading the feed every 5 minutes | The webhook | The TMS team says it drops events, so we would have to read the feed anyway. 5 minutes is well inside the goal of 30, and one way is simpler than two. A full read costs about 40 calls; 10 of 28 calls a minute stay free for customers |
| Pages refresh every 4 seconds | Websockets | Much simpler; slightly slower |
| STOP covers one shipment in the sandbox | The phone number | Test orders all share one phone. `OPTOUT_SCOPE=phone` is for a real rollout |

## What we would do next
Real WhatsApp and a phone company behind the call, a rate limit shared between processes, and delivery results from the courier (the TMS does not report them, so today "rescued" means "agreed and booked").
