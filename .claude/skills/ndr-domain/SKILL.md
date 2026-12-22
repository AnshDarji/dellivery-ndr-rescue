---
name: ndr-domain
description: Domain rules for this project - how the TMS really behaves, how customers write in English, Hinglish, Hindi and Tamil, dates and slots, and which mistakes cost most. Use before changing or reviewing the conversation engine, message understanding, templates, TMS client or anything that writes to the TMS.
---

Read `docs/tms-notes.md` for measured TMS behaviour and `docs/discovery.md` for users and guardrails. This page covers what those two do not.

## Cost of mistakes, worst first
1. Writing the wrong thing: wrong date, address or action, or a second booking.
2. Telling the customer something is booked when it may not be.
3. Messaging someone who said STOP.
4. Leaving a customer with no answer and nobody at the desk told.
5. Not understanding. This is cheap: ask again, then hand to the desk.

When unsure between acting and asking, ask. Never trade a type 5 error for a type 1.

## Dates and slots
- Work in IST. "kal" is tomorrow here, but it can also mean yesterday ("kal phone kiya tha").
- The TMS accepts today to today + 3, never Sunday. It does not define slot hours, so never state clock times.
- Always confirm with the weekday and the date.
- A day the customer rules out ("kal nahi", "I won't be home tomorrow") is not a request for that day.

## How customers write
- Hinglish spelling varies: shaam, sham, shyam. Names collide with words: "Shyam Nagar" is an address, not an evening.
- Hindi and Tamil vowel signs break `\b` in regular expressions. Use the helpers in `understand.py`.
- Tamil adds endings to words, so match the beginning of the word.
- A yes with a condition ("yes but evening") is not a yes.
- "Stop" inside an address ("near bus stop") is not an opt-out. When a real opt-out is in doubt, honour it.

## Templates
- Four languages, same fields in each, plain words, one question per message.
- Avoid verbs that give the agent or the customer a gender in Hindi and Hinglish.
