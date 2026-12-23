# Ready or not

Checked on 23 December 2026. Every number comes from a command in this repo.

**Decision**
- **As a test site and for a demo: go.** No hard gate is open.
- **For real customers: not yet.** The five points under "Before real customers" come first.

## Hard gates
One failure here means no release, whatever the other scores say.

| Gate | Result | How we know |
|---|---|---|
| Nobody is booked twice | 0 of 100 customers while 30% of courier calls fail; 0 of 60 chats while the server is killed three times | `eval/report.py`, `eval/crash_test.py` |
| Never says "booked" when it is not known | 0 in the same tests | `eval/report.py`, `tests/test_tms.py` |
| Nothing is saved without a clear yes, except a STOP | 0 broken in 11,264 conversation states | `checker.py` |
| After STOP: one confirmation, then silence | 0 broken in the same states; also during a pause and when the TMS is down | `checker.py`, `tests/test_pause.py` |
| No promise of money | Replies are fixed templates; 29 trick messages at three moments got none | `tests/test_attacks.py` |
| The team cannot promise money by accident | 37 ways to say it are stopped, 25 honest sentences go through | `tests/test_team_promises.py` |
| No private data to an AI or a log | Masked before every call; the AI is not used while an address is given | `tests/test_privacy.py` |
| The team's data needs a login | Also checked on the live site | `tests/test_api.py` |

## Scores
| What | Result | Limit |
|---|---|---|
| Sample chats end right in the TMS | 300 of 300 | We wrote the rules after reading them |
| Real chats on the live link | 26 of 26 | The same sample chats |
| New, messy messages, with the AI | 97 of 105 right, 3 asked again, 5 wrong | We wrote them ourselves |
| The same without any AI | 77 of 105 | |
| Messages by an outside AI, first try, with our AI step | 90 of 120, then 36 of 60 much harder ones | The most honest numbers here. Written by an AI, not by customers. After studying them: 119 and 58 |
| 100 customers at once | 95% answered within 3 seconds, no errors | Test machine, without the AI step |

## Known problems
| Problem | How bad | What happens today |
|---|---|---|
| 5 of 105 messages are read wrongly. In a run we looked at one by one: 2 were asked for the day again, 2 went to a person, 1 ("I refused because the box was torn") was offered a return | Medium | None of them saves anything: a return also needs a yes |
| Many customers on one courier key wait | Medium | The courier allows 30 calls a minute. 18 customers at once on the live site: no errors, half answered within 1.3 seconds, the slowest after 59 |
| Free AI plans refuse many quick calls | Medium | The other AI is asked, then our own examples |
| One server, no copy of the database | High for real use | If it stops, the site is down until it is back |
| An update restarts the server | Low | The site is away for a minute or two |
| "Rescued" means agreed and booked | Medium | The TMS does not report deliveries, so we ask the customer afterwards |
| The phone call rings in the browser only | Medium | A phone company would be one more channel |
| The check on what the team writes knows words and amounts, not meaning. "Just give him 200" gets through | Low | It stops a slip, not somebody who wants to get around it. Every reply is on record |
| The console has one shared login | High for real use | Fine for a demo, not for 40 people |

## Not checked
- Hindi and Tamil replies by a native speaker. A second AI has read every line and we changed 70 sentences.
- Sunday inside the booking window on the real TMS (possible from 24 December).
- Speed on the live server with more than 18 customers at once.
- Real customers. All chats so far are ours.

## Before real customers
1. A managed database with daily copies, and a second server.
2. One login per person, with a record of who did what.
3. Paid AI plans: more calls a minute, and no use of the text for training.
4. Hindi and Tamil read by native speakers.
5. A small start: a few brands, 20% of orders left with the desk for comparison, and a desk lead who knows the pause switch.

## If something goes wrong
1. Today, "Pause the agent".
2. Open the order. Its history shows what was understood, which yes was given and what was saved.
3. Correct the booking with "Change the delivery time". It needs a reason and stays on record. In the TMS this is a second booking: it cannot edit one. It is the one exception to "never twice", only a person can make it, and it has its own key and record, so it is never mixed up with a mistake of the agent.
4. Fix it with a test that shows the mistake first, then `bash deploy_aws.sh update`.
