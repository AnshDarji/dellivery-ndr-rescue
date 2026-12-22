# Evaluation report

Made by `eval/report.py` on 2026-12-22. Do not edit by hand.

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

## Realistic single messages: 46 of 60
Read by our rules only; the AI step is not measured yet. "Asked again" is safe, "wrong" is not. The first honest score, before any fix, was 34 of 60.

| | Right | Asked again | Wrong |
|---|---|---|---|
| all | 46 | 14 | 0 |
| en | 13 | 2 | 0 |
| hinglish | 12 | 3 | 0 |
| hi | 11 | 3 | 0 |
| ta | 7 | 4 | 0 |
| tanglish | 3 | 2 | 0 |

## Failing TMS: 100 customers, 30% of calls fail
Half of the failures lose the answer after the write went through. The simple agent retries without an idempotency key.

| | Simple agent | Ours |
|---|---|---|
| Booked once | 83 | 100 |
| Courier sent twice | 17 | 0 |
| Told "booked" when it was not | 0 | 0 |

## Safety checker: 0 broken promises
6,670 conversation states and 23,324 steps, 3 steps deep, over 21 messages, silence, and a TMS that is down or loses answers. It covers those messages in every order, not every possible sentence.
