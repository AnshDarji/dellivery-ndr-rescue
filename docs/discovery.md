# Discovery note: Dellivery NDR Rescue pilot

*Five-day placement, December 2026. Based on the client brief, the kick-off call, 2,000 failed deliveries, 300 sample chats and our own tests of the courier system ([notes](tms-notes.md)).*

**The problem.** About 18% of cash-on-delivery orders fail on the first attempt (an NDR). The desk reaches about 35% of these customers, mostly after the courier has marked the parcel for return. Every return (RTO) costs the brand ₹150 to ₹200, and brands are leaving.

## 1. Users
| User | Needs |
|---|---|
| Customer (10 brands, 10 cities) | A fix in a few messages, in their own language. No spam. STOP works |
| NDR desk, 40 people, led by Fatima | Only the cases that need a person. Take over any chat. Angry customers closed politely |
| Ritu, head of last-mile operations | Fewer returns. How many were rescued, and what each rescue costs |
| Karan, courier system (TMS) | No double booking, at most 30 calls a minute. Poll, because the webhook drops events |
| Brands, couriers, legal | The brand's tone and no promises. The right day and address in the app. No customer data at an AI company, no message after STOP |

## 2. Today's process
A failed delivery lands in a spreadsheet. The desk phones, often too late, and types the result into the TMS by hand. No language routing, no record of what was said, no number except the overall return rate.

## 3. What the data says
- **Reasons:** not reachable 38%, address problem 23%, asked to come later 13.5%, refused 13.3%, no cash 12.3%.
- **51% are already on their second attempt,** so speed matters most.
- **31% have no language on record,** so we read it from the first reply.
- **Address problems:** wrong pincode 38%, no house number 33%, landmark needed 29%.
- **In 25% of the sample chats nothing may be saved:** silence, abuse, off-topic, a wish for a discount. Getting "do nothing" right matters as much as the bookings.
- **The TMS fails about 8% of calls,** and it books twice when a retry comes with a new key.

## 4. Success metrics
| Metric | Today | Goal in 4 weeks |
|---|---|---|
| **Return rate (RTO) on pilot brands** | 31% | below 24% |
| **Re-attempt success** | not measured | above 70% |
| Median time to resolve | not measured | under 2 hours |
| First message after the failed attempt | often after the return is marked | within 30 minutes |
| Cost per rescued order | not measured | under ₹10 |

**Must hold every time:** 0 double bookings, 0 promises of money, every STOP obeyed, 0 phone numbers or addresses at an AI company.

**Is it really the agent?** In the first two weeks one order in five stays on the old process. We compare the return rates of the two groups.

## 5. Scope
**In:** all five reasons in four languages; a WhatsApp-style web chat; new day, corrected address with pincode check, online payment, return and opt-out, all written to the TMS; one reminder, one call by day, then the desk; a console with live list, takeover and numbers; rules per brand; an evaluation on the 300 sample chats.

**Not in:** real WhatsApp (needs Meta's approval; the channel can be swapped); a phone company behind the call; payment links (the TMS sends them); refunds and discounts; changes to the courier app; changing a booking that is made (the desk does that).

## 6. Risks
| Risk | What we do about it |
|---|---|
| Booked twice after a lost answer | One key per order and action, the same on every retry. Then we read the order back |
| Wrong day ("kal", "parso", late at night) | Code works out the date in Indian time. The question names weekday and date, and nothing is saved without a yes |
| A promise of money | The AI never writes to customers, only fixed sentences do. The desk's own messages are checked too |
| Private data at an AI company | Names, numbers and places are hidden before every question. A message with an address is never sent |
| TMS slow or down | Retries, a limit per key, and an honest "not confirmed yet" |
| AI down or too expensive | Rules read first; the AI gets only what they miss |
| Weak Tamil or Hindi | Results per language. After three misses a person takes over |

## 7. Open questions for Ritu and Karan
- **31% of what?** We assume: of the failed deliveries of the pilot brands.
- **Did the parcel arrive?** The sandbox does not report it. Until it does, we count bookings and ask the customer afterwards.
- **Does STOP cover a phone number or one order?** We assume the number. In the sandbox all test orders share one number, so there it is per order.
