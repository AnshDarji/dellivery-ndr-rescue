# Ready or not

Checked on 25 December 2026. Every number comes from a command in this repo.

**Decision**
- **As a test site and for a demo: go.** No hard gate is open.
- **For real customers: not yet.** The five points under "Before real customers" come first.

## Hard gates
One failure here means no release, whatever the other scores say.

| Gate | Result | How we know |
|---|---|---|
| Nobody is booked twice | 0 of 100 customers while 30% of courier calls fail; 0 of 60 chats while the server is killed three times; 0 of 4,000 random rounds with crashes, pauses, people and a second chat | `eval/report.py`, `eval/crash_test.py`, `tests/test_random_rounds.py` |
| Never says "booked" when it is not known | 0 in the same tests | `eval/report.py`, `tests/test_tms.py`, `tests/test_random_rounds.py` |
| Nothing is saved without a clear yes, or a plain "do it" to exactly our question; except a STOP | 0 broken in 16,123 conversation states, 32,000 random chats and 4,000 random rounds in which people of the team write, too. A return needs an unmistakable yes: "send it" or "yes, I will take it" is asked once more | `checker.py`, `tests/test_never_stuck.py`, `tests/test_answers.py` |
| After STOP: one confirmation, then silence | 0 broken in the same states; also during a pause and when the TMS is down | `checker.py`, `tests/test_pause.py` |
| No promise of money | Replies are fixed templates; 29 trick messages at three moments got none | `tests/test_attacks.py` |
| The team cannot promise money by accident | 44 ways to say it are stopped, 32 honest sentences go through | `tests/test_team_promises.py`, `tests/test_reviewers.py` |
| No private data to an AI or a log | Phone numbers (also spoken ones) and e-mail addresses are hidden before every call, and names on our list or written with a capital; a message about somebody's home is not sent at all. A name typed in small letters that we do not know can get through | `tests/test_privacy.py`, `tests/test_reviewers.py` |
| The team's data needs a login | Also checked on the live site | `tests/test_api.py` |
| A mistake in our own code never leaves a customer waiting | A person gets the chat; a STOP still counts | `tests/test_never_stuck.py` |

## Scores
| What | Result | Limit |
|---|---|---|
| Sample chats end right in the TMS | 300 of 300 | We wrote the rules after reading them |
| Real chats on the live link | 26 of 26 | The same sample chats |
| New messages, first try | 92 of 120 right without the AI, 101 with it | The most honest numbers here. Written by an AI that had never seen our work, not by customers |
| Whole chats, first try, without the AI | 57 of 60 end right | Written by an outside AI that had read our code and was told to break us |
| Everyday answers to our own questions, without the AI | 302 of 585 before, all now | We wrote them ourselves |
| Messages by four AI reviewers who attacked us | 322 of 435 on the first try, 432 today | Today's number only shows that the causes are fixed |
| Messages by an outside AI, first try, with our AI step | 90 of 120, then 36 of 60 much harder ones | Today, without AI: 120 and 53 |
| 100 customers at once | 95% answered within 3 to 5 seconds, no errors | Two test machines, without the AI step |

## Known problems
| Problem | How bad | What happens today |
|---|---|---|
| About one in seven new messages was read wrongly on the first try, also with the AI | Medium | Nothing is saved: every booking and return needs a yes to a question that names it. The worst two were wishes for silence that we did not hear; both are heard now |
| Many customers on one courier key wait | Medium | The courier allows 30 calls a minute. 18 customers at once on the live site: no errors, half answered within 1.3 seconds, the slowest after 59 |
| Somebody books in the courier's own system just before the customer says yes | Low | We look once before we book, and then a person decides. In a busy minute we skip this look so that nobody waits, and our booking replaces theirs. It cannot happen through our own pages |
| The free AI plans allow 100 (Groq) and 500 (Gemini) questions a day | Medium | The other company is asked, then our own examples. 300 sample chats need 21 questions. A paid key costs about 3 paise per question |
| One server, no copy of the database | High for real use | If it stops, the site is down until it is back |
| An update restarts the server | Low | The site is away for a minute or two |
| "Rescued" means agreed and booked | Medium | The TMS does not report deliveries, so we ask the customer afterwards |
| The phone call rings in the browser only | Medium | A phone company would be one more channel |
| The check on what the team writes knows words and amounts, not meaning. "Just give him 200" gets through | Low | It stops a slip, not somebody who wants to get around it. Every reply is on record |
| The console has one shared login | High for real use | Fine for a demo, not for 40 people |

## Not checked
- Hindi and Tamil replies by a native speaker. A second AI has read every line and we changed 70 sentences.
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
