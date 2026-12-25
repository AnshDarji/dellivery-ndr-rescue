# Build log

What broke or surprised us, why, and what we changed. Newest first.

## 25 Dec — The last look found the worst one
Everything was finished, and we looked once more at what had changed that day. A customer had asked for a return, and we had asked "send this order back? Reply YES". Then a person of the team took over and asked "would you like to keep it after all?". The customer said yes, the chat was handed back, and the agent sent the order back.

4,000 random rounds had not seen it, because they never asked *which* question a yes belonged to. Now they do: before every write there must be our own question about exactly that, and nobody else may have asked something in between. The same check then found a second one by itself. Somebody who types "I want to return it" and "yes" quickly, while we are slow, said yes before our question was even there. 11 of 400 rounds broke this rule before the fix, and 0 of 4,000 after it.

Four helpers then attacked the fixes of the same day. What they found is fixed, and each has a test (`tests/test_last_look.py`):
- "Yes update the pincode" saved the old pincode, "yes don't be late" sent an order back, and "ok I will confirm tomorrow" booked. The first two came from the fixes of that morning.
- The courier system was down when the customer said yes. They changed their mind, and minutes later we saved the first wish anyway.
- A new house number in Thane was saved under Mumbai, because the first three digits of the pincode are the same.
- We looked at the courier's record before every question, so a slow courier made customers wait up to a minute to be asked. Now we look just before the booking, once and quickly.
- "The rider was near my house" was read as an address, and "did my parcel get lost?" as an insult.

What we take from it: the riskiest code is the code changed last, and a random test finds only what its check asks for.

## 25 Dec — An audit with customers we had never seen

Two sets of new chats, written before reading our code, got 274 of 305 right. The misses were everyday things: "Yes I'm sure" and "जी बिलकुल" were not a yes, "thanks for your help" ended the chat, "Sahi address ye hai:" went into the street line, and "afternoon instead of morning" booked the morning. None saved anything without a yes. Each now has a test in `backend/tests/test_audit_fixes.py`. The audit also found that handing a chat back dropped the customer's last message, and that a database error could print a message into the log.

## 24 Dec — What the AI really adds
We asked the real AI about 218 test messages that had no answer on file. The most honest set, 120 messages nobody had seen: our old code alone read 92, and with the AI 101. On today's code the seven sets together give 1,058 of 1,071, but we know those sets, so that only shows that the causes are fixed.

One miss was our own mistake. We hide digits from the AI, so "around 5 pm" reaches it as "around [NUM] pm". It answered "afternoon" and overruled our rule, which had read "evening". Next to a digit our own reading counts now, as it already did for dates.

## 24 Dec — What a judge sees in ten seconds
We showed the outside AI a picture of our pages. Its three biggest points were already fixed, because the picture was a day old. These were true:
- An order that a person had taken over said "If they answer later, the agent carries on". It says that you are handling the chat now.
- Today showed an empty half circle and Cities mostly dashes, because hardly anybody has been asked yet if the parcel came. Until five customers have answered, both show what we do know.
- "Every customer was helped within 2 hours" was only true for the resolved ones, and now it says so.
- On a phone, Results explained a stream that is not there. Orders had two search boxes. The Tests page was missing from the team's menu.

## 24 Dec — "Yes, next week" booked tomorrow
The outside AI looked at the server a second time and named twelve more. One was fixed the evening before, the other eleven were real. The first one broke our most important rule. We asked "tomorrow evening?", the customer wrote "Yes, next week", and we booked tomorrow.

A yes counted if it said nothing that we knew to be a problem. "Next week" was not on that list. We tried 47 more sentences and found worse: "yes don't come" booked, too. So the rule is the other way round now. Next to a yes only words from a short list of harmless ones may stand, and at anything else we ask again. All our test chats together needed 42 different sentences of this kind, and all of them still count.

The others:
- "Take your time" came again after every "wait", but only on the real server. Between two messages it keeps the chat without its sentences, and our tests did not.
- "House No. 1402" was read as a wrong pincode.
- "No, flat 12, Green Park" kept the old street.
- A reminder in the morning asked for a yes to the evening before.
- The AI does not know which week "next Monday" is, and overruled our rules.
- If our server died in the middle of a correction, the team could never correct that order again.
- The numbers on Results counted what the judges' own test chats cost.

Then three testers wrote about 900 messages against the new rules. "Yes, I will pay cash" had sent a payment link, and "ok send me the pincode" had saved an address. "No, gali number 4" threw the flat and the building away. "1456, 2nd Main, 560085" lost its house number, because four digits looked like a bad pincode. All of these are tests now (`test_server_review_2.py`).

## 23 Dec — Random rounds found four bugs that 2,500 tests had missed
Seven of the twelve bugs below needed two things to go wrong together. So we let a program mix them: random messages, our server dies, the courier system loses answers, the team pauses the agent, takes over or hands back, and a second chat about the same order is open. After each step it checks our promises. In the first 400 rounds it found what nobody had thought of:
- The team hands a chat back after a booking, and we ask "Do you still want your order?".
- An answer got lost and we are still checking if the booking was saved. The team hands the chat back, and we stop checking.
- Our server dies in the middle of a booking, and a person takes over before it is back. Nobody learns that the parcel is booked.
- An empty "ok" to "do you deliver to this pincode?" counted as a no.

Now 4,000 rounds hold every promise. The version before them broke one in 25 of 400. A short version runs with every change (`test_random_rounds.py`).

We also asked the real courier system what it does with a booking after a return. It accepts it: the last write wins.

## 23 Dec — An outside AI named twelve bugs in the server, and all twelve were real
We gave it the server code and asked for bugs that it could trace line by line. Before changing anything we wrote a test for each one, and all twelve showed the bug. The worst:
- **An old answer.** Our key makes the courier system repeat its first answer. The team had moved a booking, and a second chat still said "booked for Tuesday". We look at the order itself now.
- **A yes to something we never said.** "Yes, tomorrow evening, leave it with the guard" booked at once, though our question did not name the guard. It is read back first now.
- **Noon.** Saved at 11:59, our server dies and is back at 12:01: we said that we cannot come, and the parcel was booked. We look first now.
- **A slow worker** lost its turn on a chat after five minutes, did not notice, and started again and again.
- **A pause** while we read the new orders: some were saved and never written to.

Playing these chats showed three more. "Leave it with a neighbour" was ignored, because we only knew "my" and "the". "Padosi ko mat dena" (not to the neighbour) was not understood. "No need to call" counted as a STOP.

We had more than 2,400 tests, and they missed all of it. They broke one thing at a time. Most of these bugs need two: a crash at noon, a pause in the middle, a second message in the same moment.

## 23 Dec — "Back on Sunday, so Monday" was booked for today
An outside AI read our transcripts as the customer. On a Monday, somebody wrote "I am back on Sunday" and then "Monday morning", and we booked that same Monday. Now Monday is only today if nobody told us that they are away. After three days that do not work, a person looks for one.

It also found replies that push or ignore people. "Wait" got "take your time" and at once the same question again. A customer who sent a landmark and then a pincode was handed over as "not understood". "The same drama every day" got a list of our services. Each of these is a test now (`test_answers.py`).

Its own Hindi and Tamil proposals were checked by three separate reviewers, who rejected some: one Tamil word for "chat" also means "whip". Two testers then wrote 230 more chats. "Yes, but flat 4" had replaced the whole street, and "who said I do not want it?" in Tamil was read as a no. Not one of them is a customer, and that limit stays.

## 23 Dec — The rules said two pages, and ours had three
We went through the official list line by line, with an outside AI as the judge.
- **The discovery note may have two pages. Printed, ours had three.** It has two now, and a test counts.
- **ARCHITECTURE.md said we use the webhook "as a hint". Nothing ever registered it.** The TMS team says it drops events, so we read the feed anyway, every 5 minutes. We took the unused code out.
- **No document named the cost of a rescue.** Calculated with real prices it is ₹1.21 if customers answer as in the samples, and ₹15 if only 35% answer. The calls are 92% of that, not the AI.
- **Results looked like a failure:** "7 of 52 rescued", when 40 of the 52 are test orders with nobody behind them. Silent customers have their own list and their own stream now, and "needs you" means that somebody waits.
- While trying the new README tour we found that the real courier system refuses 411001, 110001 and 400001. Our own copy accepts them, so no test had shown it. The rule is in `tms-notes.md`.

## 23 Dec — "Yes, I will take it" sent the parcel back
We gave an outside AI all our code and asked for 60 whole chats that break us. It named five it was sure about. 57 ended right on the first try, and three of its five were real bugs: a change of mind in Hindi letters, "UPI nahi chahiye" read as "I don't want it", and "address thappu" kept as part of the address.

Then we read all 60 chats as the customer, also the 57 good ones. "No, I want the order" got the return question a second time. "Thanks bro" called a person. "Call before coming" was silently lost when the customer changed the time. So we wrote down 117 everyday answers to our own questions, each in five ways of writing, with what we must say next. Without the AI only 302 of 585 were right. "Online" was no answer to "pay online, or another day?".

**The two worst ones we found while fixing the others.** To "Should we send this order back?", "yes, I will take it", "ok, I accept" and "yes, the parcel please" counted as a yes, and the parcel went back. That was older than today, and no test had asked for it. Now only plain words may stand next to a yes to a return. And "yes, and come tomorrow evening" after the address question booked the delivery and forgot the new address.

**What we learned:** the right ending does not prove the right replies, and our own questions deserve more tests than strange messages do.

## 23 Dec — Always right, and it sounded like a wall
We read ten ordinary chats as the customer. Nothing was booked wrongly, and still we would have been annoyed. "Hello" got "I can only help with your delivery" and no question. "How much do I have to pay?" was not answered, although we know the amount. "Next week" was off topic. "Where is my parcel?" after a booking went to a person. Somebody who said the address is right and then sent a landmark and a pincode was ignored three times. None of our 1,500 tests had noticed, because they only looked at what the courier system holds at the end.

Now each of these moments is a test (`test_manners.py`). The question also says "Tuesday, 22 Dec (tomorrow)": people notice a wrong "tomorrow" sooner than a wrong date. A torn box or a wrong colour goes to a person instead of a return.

The team's pages had their own contradiction: "Today" said 39 orders, "Orders" said 78, because one of them also counted the judges' test chats. Those have their own list now.

And on a laptop "Orders" opened and then jumped to the bottom by itself. The first order was one a person had already taken over, and the page put the cursor into its reply box. The cursor goes there only after somebody presses "Reply to the customer" now. We saw it only in a picture of the live page.

## 23 Dec — "Stop the return" became a STOP
We froze a copy and let four AI reviewers attack it, one for each language group and one for safety. They wrote 435 messages before they saw our rules, and 322 were read right. The misses looked like 94 bugs and had about nine causes. The worst: 15 customers would have been silenced or offered a return nobody asked for, and 15 wishes for silence were not heard. Nearly always we had found a word and not asked what it belongs to: "stop the return", "no need to call", "not received".

So we stopped adding phrases and rebuilt the reader. It works in layers, each layer takes out what it understood, and every day and time gets a verdict from the words around it (`when.py`). Two writers who had never seen our work then wrote 120 messages: the old version read 76 right, the new one 92, both on the first try and without the AI.

**What no reviewer found, random words did.** 44,000 random chats showed a crash: "dont kalaila", a time with a Tamil ending after a "don't". A customer who wrote that would have waited forever. Now random chats are part of the tests, and if our own code ever fails on a message, a person gets the chat (`test_never_stuck.py`).

## 23 Dec — The free AI ends after 100 questions a day
In the evening the AI stopped answering. Groq allows 100 free questions a day, Gemini 500, and our own tests had used them all. The live site went on with rules and examples, as planned, but the judges would have met our weaker version. Two changes. The AI's answers are kept on file, so testing costs nothing (`eval/recorded.py`). And we measured, on those answers, when asking helps: for unclear messages, a change of mind, several days, or 12 words and more. The 300 sample chats now need 21 questions instead of 110.

We also thought about rotating the keys of several free accounts. Groq's policy forbids exactly that, and accounts can be suspended without notice. Losing the AI while the judges test would be worse than a limit, so we did not.

## 23 Dec — Going live, and "not tomorrow, the next day"
**Live.** AWS refused CloudFront: a new account must be verified first. The script had a second way ready, a server with its own certificate, and the site was up at the first try. 26 of 26 chats through the judges' hooks ended right in the real TMS (`eval/run_live.py`), on sample chats we know.

**The wrong day.** Another AI reviewed our plan and gave a Tamil test sentence: "I can't come tomorrow, try the next day". We asked: "tomorrow evening?" The agent did not know the words "next day", skipped them and took the only day it knew. Nothing is saved without a yes, but a customer in a hurry says yes. It now counts from the day that was turned down, and asks when that is not clear (`test_next_day.py`).

## 23 Dec — The AI said no 34 times
The first run with real keys looked good, 86 of 105 messages right, until we read the log: Groq had refused 34 of 46 questions with a 429, because its free plan allows only a few a minute. Judges who play many chats at once would have met the same. Now the other company is asked when one gives no answer: 96 right in the same fast burst, 97 at a calm pace (`eval/report.py --llm`). With 77 right without any AI, a day when both are down is worse, not broken.

## 23 Dec — Rules alone 29, together with the AI 36, the AI alone 51
A second set of 60 outside messages was much harder: changed minds, two wishes in one, voice typing ("send thursday mourning call bee four coming"). The strange part was the order of the scores. The AI alone beat our agent that has the same AI, because our rules answered long messages too early and the AI was never asked. And most of the AI's own mistakes were dates, which we hide from it and our rules read well.

So each does what it is good at. A short, plain message is read by rules: free, instant, private. A long one, or one with a "wait, no" in it, is read by both: the AI says what is wanted, the rules add dates and requests. What an AI may never decide stays with code: STOP, a yes, anything about money, an address. Now 58 of 60. When the AI is busy, the rules decide alone, as before.

## 23 Dec — "Not home tomorrow, come the day after" failed 12 out of 12
We let another AI write 120 messages as customers would type them, and ran them once before touching anything: 90 right. One kind failed every time, in all languages: two days in one message, one of them ruled out ("kal ghar pe nahi hu, parso shaam ko aana"). Our tests had such sentences, but always with a tidy "not tomorrow, Wednesday". In 28 of the 30 failures our rules had answered too early, so the AI was never asked.

What changed: each day now owns the words up to the next day, and a day with a "no" around it is dropped. One small table turns quick spellings ("kl", "nhi", "phn") into the usual ones before reading; addresses stay as typed. "Bot venam" no longer returns the parcel, "pata nahi" is no longer an address. The tests use other sentences of the same kind (`test_real_typing.py`).

The same AI read our Hindi and Tamil replies. Best find: "वापसी" alone can sound like money back, in a product that must never mention refunds. We changed 70 sentences and kept our own where a yes must say exactly what will be saved.

## 23 Dec — The rule we only kept for the machine
In the first call the client told us that somebody on the desk had offered 10% off, and the brand sent the bill. We made such a promise impossible for the agent and forgot the desk: our own console sent "10% off" without a word. Now the team's replies are checked too. The first version looked for words, and 14 of 20 new tries got past it. The better rule is about the amount: the only sum anybody may write is the one of this order. What is stopped is on record, without the words, and a sentence that may be sent is offered in the customer's language (`test_team_promises.py`).

## 23 Dec — Two outside reviews and what survived them
We gave our plan to two other AIs and ran their test messages instead of arguing with them. Most passed on the live site: a yes with a "but", a discount as a condition, STOP in Hindi and Tamil without the word, an order inside a trick, five to midnight. Three did not (`test_outside_review.py`):
- **A phone number in words** ("nine eight seven six...") went to the AI unmasked. Our rule 5 was broken, by messages we had not thought of. Now four number words in a row are hidden, in every language.
- **A forgotten address.** Somebody gives a new address, skips the landmark question and says "tomorrow evening": we would have booked the old address again. Now the day waits until the address is complete.
- **"A wedding tomorrow, the day after that"** was asked again. It can only mean one day.

One piece of advice we did not take: breaking off a booking when a person takes over in the same second. Then nobody knows if it was saved.

## 23 Dec — A switch we did not have
We could take over one chat but not stop the agent. The first idea, a simple on and off, had two holes. A customer who wrote "yes" and then STOP during a pause had the STOP waiting behind the yes, so STOP now jumps the queue. And our console login is public, so one visitor could have switched the agent off for every judge after them: on the test site a pause ends after 15 minutes, and the judges' own test chats are never paused (`test_pause.py`).

## 23 Dec — We stopped at "booked", and the pages stopped at seven cities
**The promise.** The tools we read about stop at the new booking, or trust the courier's word that it arrived. So did ours. Now the agent asks once, after the promised time: did you get it? A "no" goes to the top of the desk's list, next to what we promised and what the courier's record says, and it no longer counts as a rescue. Our own numbers got worse and truer.

**The pictures.** Famous cities had a drawn monument, every other town a grey stone. With 30 cities the page looked half empty, and a customer in Sasaram got less than one in Mumbai. Now each town draws itself from its pincode: the first digits decide between sea, hills, desert, river and plains, the rest picks the buildings.

**Too much of it.** Then we put towns everywhere: behind every page, above every order. The owner's verdict: crowded. We took out what answered no question. Today went from nine boxes to one, and the first page kept its monuments.

**The numbers.** The first design showed "88%" for 7 of 8 parcels and marked the "worst hours" in orange even when every hour was the same. With fewer than 5 answers we now show the count, and hours are marked only when they clearly stand out.

**A reviewer's catch:** adding a column to a table does nothing for a database that already exists. Orders saved before would have shown the "unknown city" picture for ever. The column is now added by itself, and the next sweep of the feed fills it.

## 23 Dec — "I didn't cancel the order" could send the parcel back
Three reviewers read our build plan against the code. They found that two known bugs were worse than we thought. A customer writes "I didn't cancel the order". We read "cancel", asked "Should we send it back?", and a quick "yes" returned the parcel. And "my otp is 482913" was read as the pincode of the address.

**What changed**
- "I didn't cancel", "I never refused it" now mean: I still want it. In four languages, before the AI or the examples see the message.
- A one-time password is never used for anything. The customer is told not to share it.
- An "ok" from the courier system is no proof. Its answer, or the shipment itself, must show the change. Otherwise we say "not confirmed". We checked all five real answers on 23 December: each one shows its change.
- "Call me before coming", "leave it with my neighbour", "give it to the guard" now reach the rider. The question repeats them before the yes. The courier gets our own fixed words, never the customer's, because those can hold a name or a phone number.
- STOP in one chat now silences every other chat about the same order.
- "Is this really from the shop?" gets an answer with something to check: the amount of the order.

**Lesson:** a word that means "no" next to a word that means "return" needs its own test. The costly mistake is not the message we miss, it is the one we read the wrong way round.

## 23 Dec, night — One slow courier system could stop the whole site
100 judge chats at once, all waiting for a courier system that says "try again in a minute": our site stopped answering everybody, even its own health check. The web framework lets only 40 requests wait at the same time. Now 400 may wait, and the health check answers in 0.01 seconds during the same test. A test keeps it that way.

**That fix woke up a worse bug.** An hour later we ran the crash test again: 0 of 60 chats finished. Some requests held a database connection while they waited for a second one. With 40 at a time there were always enough. With 400 they took them all, and everybody waited for everybody. After a restart on a busy day this would have frozen the live site. Now no request ever holds one connection while it asks for another. The test for it runs a whole chat with one single connection. Crash test: 60 of 60 again, in 22 seconds instead of 65.

**Lesson:** after a change to speed or load, run the crash test again, not only the unit tests.

**Plan B for the live link.** New AWS accounts are sometimes not allowed to use CloudFront until AWS has checked them. The launch script now notices this and goes on without it: the server gets its own certificate through Caddy. Rehearsed against a pretend AWS, and the Caddy part run for real in Docker.

## 23 Dec, night — Half of all yeses were not heard
We tested 138 ways to say yes. The agent missed 68: "done", "perfect", "👍👍", "pakka", "ஓகே", "कर दो". Each of those customers would have agreed and got no booking. Then we wrote chats the way a polite person writes, and 18 of 35 failed. The main reason: people agree by repeating the question. "Yes, please send it back." "Haan, link bhej dijiye."

**What counts as a yes now:** a clear yes-word and nothing else; or a yes that repeats exactly what we asked. Another day, time or address, a "but", a question mark: not a yes. 11 tests hold the line on what must not count, because a false yes books a delivery nobody wanted.

**How we worked:** write a fresh batch of whole chats, run it once, note the score, fix the causes, write the next batch.

| Fresh batch | Right at the first try |
|---|---|
| Short and messy | 38 of 38, then 36 of 42 |
| Long and polite | 17 of 35, then 31 of 40 |
| Angry, old, confused, in a hurry | 31 of 39 |
| Mixed | 32 of 40 |
| Mixed, after all of the above | 36 of 38 |
| Mixed, one more | 30 of 38 |
| Refund demands, wrong pincodes, changed minds, mixed languages | 36 of 38 |

After the fixes all 351 end with the courier system exactly right, and they are now tests (`eval/data/hard_chats.jsonl`). We wrote these chats ourselves, so the fair number is the last three fresh batches together, 102 of 114 (89%), not the 351. The AI step is there for the rest.

**The worst ones we found**
- "STOP. I do not want this." was not a STOP, because the message had more than three words.
- "सुबह।" was not "सुबह": the Hindi full stop counted as part of the word, so the last word of every properly written Hindi sentence was lost.
- "Online nahi, cash dunga" offered online payment.
- While we waited for a yes, the look-alike matcher could change the subject. Now it is not asked then.

## 23 Dec, night — We killed our own server three times, and found four frozen customers
We ran 36 chats at once with a courier system that fails one call in four, and killed the server in the middle. Good news: nobody was booked twice and nobody was told "booked" when it was not. Bad news: 4 of 36 customers got no answer for up to five minutes. Their chat was still leased to the dead server.

**Why the lease is that long:** one message may have to wait for the courier system several times, and two workers must never handle the same chat. **What we changed:** there is only one server process, so any lease found at startup belongs to a dead one. It is freed at once. And when the customer sends the message again, they now hear the answer to the first one too, instead of silence.

`eval/crash_test.py` repeats this with 60 chats: 60 of 60 end with exactly the right booking.

**Also:** a pincode is now asked once an hour, not every time. With 30 courier calls a minute, asking twice makes someone else wait.

## 23 Dec, night — Three features from reading how others fight failed deliveries
We read what courier and voice companies write about this problem. Three things came up again and again: bad addresses, customers who never answer a message, and systems that fail in the middle.

- **Share my location.** ClickPost quotes MIT research that 20 to 30% of written pincodes in India are wrong. The customer can now tap a button; the phone's place becomes a DIGIPIN, India Post's open address grid, about 4 by 4 metres. It goes into the landmark, the only free field the courier system has, after the usual yes. We refuse a place the phone is not sure about (more than 100 metres off). No map company and no AI sees it.
- **A phone call after silence.** Ekart's voice agents make over 100,000 follow-up calls a month. Ours rings in the customer's web page: one call per order, by day only, never after STOP. It speaks our fixed messages with the device's own voice, and the keys send ordinary replies, so a call cannot do anything a chat cannot. It is not connected to a phone company yet.
- **Break the courier system.** A switch in the live chat makes the courier system save the booking but lose its answer, twice. The booking still exists once, and the page says how often the answer got lost.

**Skip the wait** lets a judge see the reminder, the call and the handover in seconds instead of an hour and a half.

**What broke while building:** pressing "Start again" while a message was on its way put that message into the new chat. Now an answer that belongs to an old chat is dropped.

## 23 Dec, night — The agent understood 37 of 105 new messages. Now it understands 77
All 300 sample chats passed, which felt safe. Then we wrote messages the way people really type them, and the agent understood barely a third: "delivery wala aaya hi nahi", "is this a scam", "kis company se ho", "cash khatam ho gaya".

**What we did, in order**
1. Wrote 133 new messages and scored them before changing a rule: 53 right. Improved the rules until they passed.
2. Wrote 98 more to see if that was real: only 64 right. Rules alone had hit a ceiling: we were learning sentences, not meanings.
3. Built `similar.py`: when the rules are lost, it looks for the most alike example among about 500, by small pieces of letters. It runs on our own server, needs no key and shows nothing to an AI company. The AI still comes first when there is one; this is the net under it.
4. Wrote 105 blind messages and ran them once: old agent 37, new agent 66. After fixing a few day names and tuning the matcher on its own examples only: 77, with 24 asked again and 4 read wrongly. Nothing wrong is ever saved, because every write needs a yes.

**New things the agent can do**
- "Nobody came." Couriers sometimes mark a failed attempt without going. The agent says sorry, books again, leaves a note for the courier, and the team sees who said it and how often.
- "Is this a scam?" It says who it is and that it never asks for an OTP, PIN or card number. Then it repeats its question.
- A village without house numbers can now get its parcel. Before, the agent asked for a number three times and gave up.
- "Kal koi nahi aaya": "kal" is also yesterday.

**Bugs found on the way:** "reduce 50 rs" looked like a house number, so nobody asked what it meant. The brand setting `tone` was in our settings file and did nothing; formal brands now greet formally. "Tell me a joke" could be taken for a landmark.

## 23 Dec — Rehearsing the launch before the launch
We read the AWS script line by line and ran it against a pretend AWS, because it had never been run. **What we found:** the server got its fixed address while it was still downloading software, and that switch can cut a download off and leave the server half installed. It now waits for the fixed address first. An update also gave the app only five seconds to start; it now waits until the app answers. We added `login` (shows the console login again), and the log now includes the installation. Still true: a rehearsal is not the real AWS.

## 23 Dec — We used the site as three people: a visitor, a customer and a team member
We walked every page on a laptop and a phone, wrote down where we got stuck, and fixed it.

**What was really broken, not only ugly:**
- The team could not finish an order. The only way out was to hand it back to the agent. Now there is "Mark as finished"; if the customer writes again, the order comes back to the team, and nothing can be booked by the agent.
- Orders paid online, where a delivery still has to be booked, were hidden under Finished. They now wait under "Needs you".
- "We understood" could say "not clear, so we ask" next to a finished booking, because it looked at the last message instead of the last clear one.
- Search only knew order numbers, which the list does not show. It now finds a city or a shop too.
- An order without a city showed the shop's name as if it were a city, and every town without a landmark had the same drawing. Towns now get a highway milestone with their own letters.

**What we made simpler:** one place for the counts instead of three, details behind one tap on Results and Tests, chat buttons in the customer's language, STOP small and apart from the normal replies, plain words instead of ours, and a sign-in page that says what is behind it.

**The drive across India** is a choice now: without a tap the page scrolls as usual. Each quote on the globe is one our agent understands; we left out Marathi, Telugu and Bengali script because it does not read them.

## 23 Dec — A logo with an idea in it
The icon in a blue square looked like every template, so it is gone. The name is now the logo, and its "u" is a U-turn: a parcel on its way back turns round. The browser tab shows only that "u", dark on light tabs and white on dark ones.

## 23 Dec — Gold, and a truck that drives as you scroll
Buttons, ticks and highlights are gold now; orange still means a problem and nothing else. Scrolling down drives the truck forward over the globe, scrolling up reverses it. When the globe is out of view the truck continues on a small road at the top, where each part of the page is a parcel that turns from orange to gold.

**What went wrong first:** the first version dropped to 26 frames a second on a processor slowed down four times, because it changed a style on the whole page in every frame and kept turning a globe nobody could see. It now touches only the truck, and only while it moves: 60 frames a second in the same test. With "reduce motion" switched on, the globe and the wheels stay still.

## 23 Dec — Final design, and a gap it exposed
**What changed:** the whole site was rebuilt in one approved design. Orders, Results and Tests are now separate pages in plain words, and "Try it as a customer" on the landing page is the live agent. Seven Indian landmarks stand on a turning globe; each city's failed parcel is booked as the van passes.

**What the design exposed:** its main button, "Change the delivery time", was not allowed in the case it was drawn for. The desk could change a booking only while a chat was finished, but a customer who asks for another time is handed to the desk first. The desk may now also change it when the chat was handed over for exactly that reason (`change_after_done`), and never after STOP. A test shows both. Checked on the real TMS: one booking by the agent, one replacement by the desk, and the shipment shows the new time.

**Counting:** the Results page puts every order in exactly one stream, so the streams add up to the total. A booked order whose customer wants another time counts as rescued, so the diagram and the headline agree.

**Known gap:** orders where the customer switched to online payment are "finished", and the page says that a delivery still has to be booked, but they do not appear under "Needs you".

## 23 Dec — Bright working pages over the Sea Link
The dark console felt flat next to the landing page. The chat, console, numbers and proof pages now sit on bright frosted glass over the Bandra-Worli Sea Link at golden hour: an Indian road that joins two halves of a city. The glass is 80% opaque, so text stays readable over any part of the picture.

## 23 Dec — New look
We compared looks on our own content and chose "Dusk": a real photograph, one glass panel, calm slate for the working screens. One animation tells the story: a waiting order settles when the customer's yes arrives. It plays once, can be replayed, and is still for people who ask for less motion.

Design guides used: Hallmark, genjutsu and unslop-anything. Hallmark's checker went from 24 failures to 2, both false alarms about fields that now come from one shared helper. An automatic accessibility check (axe) finds no issues on the six screens, and nothing spills over at 320 to 1920 pixels.

## 23 Dec — Backend, screens and the first run on the real TMS
**Result:** 9 of 9 sample chats in three languages ended correctly on the real sandbox through the judges' hooks, with one write each.

**What broke:**
1. **Our log filter broke the server's own log.** It blanked the values the log line still needed. Seen only on a real server, not in tests. Now each value is cleaned separately, with a test.
2. **The reliability lab made us look too good.** Our "simple agent" booked again on every "yes", so it double-booked 99 of 100. That is unfair. With an agent that remembers the first yes, it is 17 of 100, and that is the number we show.
3. **"First sweep is old news" was fragile.** A crash halfway would have messaged thousands of old customers. Now the age of the failed delivery decides.

**Decisions:**
- A conversation is protected by a lease in the database, not an open transaction, because one message may wait a minute for the TMS.
- The AI can never produce a "yes". Only the customer's own words can.
- While an address is being given, the AI is not used at all.

**Not measured yet:** the AI step with real Groq and Gemini keys.

## 22 Dec — Fixing what the review found
**The worst one:** we asked "should we send this order back?", the customer went quiet, and our reminder said "reply so we can deliver it". Their "yes" returned the order. The reminder now repeats the open question.

**The subtle one:** the TMS answers a repeated key with the *first* result. A second chat about the same shipment would have confirmed Wednesday while Tuesday stayed booked. The client now compares the answer with the request; if they differ, the customer hears "not confirmed yet" and the desk is told.

**Changed our mind:** the agent now asks for a day after an address fix and books it, instead of leaving that to the desk. So an NDR can have an address write and one booking.

**Assumed:** slots for today close at 12:00, 17:00 and 21:00 IST. The TMS does not define them.

## 22 Dec — 60 new messages showed what 300/300 was hiding
**What happened:** we wrote 60 realistic messages the rules had never seen. The rules understood 34. They got 300/300 on the sample chats because those reuse a few sentences.

**The serious part:** six ways of saying STOP were missed, such as "leave me alone" and "remove my number". "Return my money" was read as a request to return the order.

**What we changed:** fixed those, which gives 40 of 60. Those fixes were made after seeing the messages, so only the first score is a fair one. The rest is left for the LLM step. We also planted bugs in a copy of the agent: the sample chats missed many of them, so we added tests for what a customer is promised.

Run `.venv/bin/python eval/run_messages.py` for the current score.

## 22 Dec — TMS client, conversation logic and first eval
**What we did:** built the TMS client, a fake TMS that copies the measured sandbox behaviour, rule-based understanding in four languages, the conversation engine, and an eval that checks what ended up in the TMS. No LLM, database or live TMS calls yet.

Run from the repo root:
```bash
python3 -m venv .venv && .venv/bin/pip install -e 'backend[dev]'
(cd backend && ../.venv/bin/pytest)
.venv/bin/python eval/run_eval.py                     # 300 sample chats
.venv/bin/python eval/run_eval.py --file paraphrases  # 40 reworded chats
```

**Scores** (with 8% of TMS calls failing): first run 290/300, after one fix 300/300; reworded set 40/40.
**Read these with care.** The sample chats come from a small set of templates, and the rules were written after seeing them. The reworded set was written by the same author as the rules. Neither number predicts accuracy on real customers. "Redirect" is also easy to pass, because it is what the agent does with anything it does not understand.

**Findings and decisions:**
1. **"Full address:" was saved as part of the address** in all 10 first-run failures.
2. **"I will not be home tomorrow" was read as "deliver tomorrow".** Found by a hand-written edge case, not by the sample chats.
3. **An address fix or prepaid switch does not book a delivery in the TMS.** With one write per NDR, someone still has to book it. We flag these for the desk (`book_delivery`) and tell the customer the team will arrange it. *Open question for Ritu and Karan: may the agent also book the re-attempt after an address fix?*
4. **Same-day slots have a cutoff we chose ourselves** (08:00, 11:00 and 15:00 IST for morning, afternoon and evening), because the TMS doesn't define slot hours. To confirm with Karan.
5. **If a write's outcome is unknown after retries,** the client re-reads the shipment. If it still can't tell, the customer hears "not confirmed yet" and the desk takes over.

**Assumed in the fake TMS, to check against the sandbox:** a 500 can arrive after the write was applied, Sundays return `BAD_DATE`, the error body's shape, and `next_attempt` containing the date and slot.

**Still to do:** native-speaker review of the Hindi and Tamil messages; per-brand tone and allowed actions.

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
