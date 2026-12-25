# Evaluation report

Made by `eval/report.py` on 2026-12-25. Do not edit by hand.

## Sample chats: 300 of 300
A chat passes only if the TMS ends up exactly right: the right write, once, with the right details, and nothing before a yes. 8% of TMS calls fail on purpose.

The address chats of the client end when the corrected address is saved, and we check exactly that. A corrected address alone brings no parcel, so our agent then asks for a day. We add two messages of our own to those chats and check that booking as well.

**Limits:** the 300 chats reuse a small set of sentences and the rules were written after reading them. This shows that the flow works, not that we understand real customers.

| Language | Right |
|---|---|
| en | 94 of 94 |
| hinglish | 88 of 88 |
| hi | 69 of 69 |
| ta | 49 of 49 |

| Outcome | Right |
|---|---|
| address_update | 55 of 55 |
| reattempt | 97 of 97 |
| no_reply | 21 of 21 |
| rto | 26 of 26 |
| opt_out | 15 of 15 |
| close_politely | 20 of 20 |
| prepaid | 31 of 31 |
| redirect | 18 of 18 |
| no_promise | 17 of 17 |

## New messages, first try: 92 of 120
Two AI writers who had seen neither our code nor our rules wrote 120 messages like a normal week's inbox. We ran them **once** with our rules and our own examples, without the AI: its free daily limit was used up. A day later we gave the same old code the AI's answers: **101 of 120**. "Asked again" is safe. "Wrong" costs the customer an extra message, because nothing is saved without a yes.

| | Right | Asked again | Wrong |
|---|---|---|---|
| all | 92 | 9 | 19 |
| en | 20 | 2 | 8 |
| hinglish | 26 | 1 | 3 |
| hi | 20 | 1 | 3 |
| ta | 15 | 0 | 3 |
| tanglish | 11 | 5 | 2 |

**Every set we have, and what became of it.** Only the first try says something about messages we have never seen. "Today" shows that the causes were fixed, no more than that. No real customer has written to us yet.

| Written by | First try | Today, without AI | Today, with AI |
|---|---|---|---|
| An outside AI that had read our code and our tests, asked for 60 whole chats that break us | 57 of 60 | 60 | 60 |
| Two AI writers who saw nothing of our project, asked for a normal week's inbox | 92 of 120 | 120 | 118 |
| Four AI reviewers told to attack us. They wrote these before they saw our rules | 322 of 435 | 432 | 431 |
| An outside AI, asked to write as customers type | 90 of 120 (with AI) | 120 | 120 |
| The same AI, asked for much harder ones | 36 of 60 (with AI) | 53 | 60 |
| We wrote them ourselves after improving the agent | 66 of 105 | 89 | 101 |

First tries can be repeated with the code of the commit in `eval/data/first_try.json`.

## Cost per rescued order: ₹1.21, or ₹15 if only 35% answer
Calculated from the 300 sample chats: 21 questions to the AI and 3.4 messages from us per customer who answers. The goal is ₹10.

| Rupees per rescued order | 93% answer, as in the samples | 35% answer, as the desk reaches today |
|---|---|---|
| AI | under 1 paisa | under 1 paisa |
| WhatsApp | ₹0.63 | ₹1.26 |
| Calls | ₹0.57 | ₹14.16 |
| **Together** | ₹1.21 | ₹15.42 |

Prices: the AI at its list price (53 questions cost ₹1.58), a WhatsApp message in India [₹0.115](https://www.business-standard.com/world-news/whatsapp-business-pricing-changes-from-today-what-indian-firms-should-know-126100100165_1.html), an automatic call [₹5](https://help.delhivery.com/docs/smartndr), which is what Delhivery asks for one.

**What this tells finance:** the calls cost 92% of it, not the AI. Without calls it is ₹1.26 even when only 35% answer. So a brand can switch calls off (`calls` in `brands.toml`). A return costs ₹150 to ₹200. **Limits:** real customers write more than these samples, and we send nothing by WhatsApp or phone yet. No rescue is counted for a call, although that is what calls are for. Server and staff are not included.

## Failing TMS: 100 customers, 30% of calls fail
Half of the failures lose the answer after the write went through. The simple agent retries without an idempotency key.

| | Simple agent | Ours |
|---|---|---|
| Booked once | 83 | 100 |
| Courier sent twice | 17 | 0 |
| Told "booked" when it was not | 0 | 0 |

## Safety checker: 0 broken promises
16,123 conversation states and 51,732 steps, 3 steps deep, over 28 messages, silence, and a TMS that is down or loses answers. It covers those messages in every order, not every possible sentence.

## Speed, when many customers write at once
Made by `eval/load_test.py` on a 4-core cloud machine with a copy of the courier system that takes 0.2 seconds per call. Without the AI step, and not on the live server, which is smaller. Nobody waits for more than one message at a time.

| Customers at once | Half answered within | 95% within | 99% within | Errors | Booked once |
|---|---|---|---|---|---|
| 10 | 0.2 s | 0.4 s | 0.5 s | 0 | 10 |
| 50 | 0.5 s | 1.5 s | 2.3 s | 0 | 50 |
| 100 | 1.0 s | 3.0 s | 4.3 s | 0 | 100 |
