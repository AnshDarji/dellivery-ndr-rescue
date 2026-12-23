# Evaluation report

Made by `eval/report.py` on 2026-12-23. Do not edit by hand.

## Sample chats: 300 of 300
A chat passes only if the TMS ends up exactly right: the right write, once, with the right details, and nothing before a yes. 8% of TMS calls fail on purpose. After each address fix the chat goes on to book the delivery.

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

## New, messy messages: 97 of 105
Read by our rules, then the AI for what they miss. "Asked again" is safe. "Wrong" costs the customer an extra message, because nothing is saved without a yes.

**How fair is this?** We wrote these 105 messages after improving the agent and ran them once: 66 were right. The agent we had the day before got 37. After that first run we fixed a few day names and tuned the matcher on its own examples, so the score above is a little flattered. On the 291 messages we did study it gets 288, which says little.

| | Right | Asked again | Wrong |
|---|---|---|---|
| all | 97 | 3 | 5 |
| en | 27 | 1 | 2 |
| hinglish | 27 | 2 | 1 |
| hi | 18 | 0 | 2 |
| ta | 15 | 0 | 0 |
| tanglish | 10 | 0 | 0 |

## Failing TMS: 100 customers, 30% of calls fail
Half of the failures lose the answer after the write went through. The simple agent retries without an idempotency key.

| | Simple agent | Ours |
|---|---|---|
| Booked once | 83 | 100 |
| Courier sent twice | 17 | 0 |
| Told "booked" when it was not | 0 | 0 |

## Safety checker: 0 broken promises
11,264 conversation states and 39,690 steps, 3 steps deep, over 27 messages, silence, and a TMS that is down or loses answers. It covers those messages in every order, not every possible sentence.

## Speed, when many customers write at once
Made by `eval/load_test.py` on a 4-core cloud machine with a copy of the courier system that takes 0.2 seconds per call. Without the AI step, and not on the live server, which is smaller. Nobody waits for more than one message at a time.

| Customers at once | Half answered within | 95% within | 99% within | Errors | Booked once |
|---|---|---|---|---|---|
| 10 | 0.2 s | 0.4 s | 0.5 s | 0 | 10 |
| 50 | 0.5 s | 1.5 s | 2.3 s | 0 | 50 |
| 100 | 1.0 s | 3.0 s | 4.3 s | 0 | 100 |
