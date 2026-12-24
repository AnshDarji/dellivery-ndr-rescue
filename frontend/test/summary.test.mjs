// Every line under a title, checked against numbers we can count by hand. Run: npm test
import assert from 'node:assert/strict'
import { test } from 'node:test'
import { sampleWeek } from '../src/cities.ts'
import * as say from '../src/summary.ts'

const none = { morning: [0, 0], afternoon: [0, 0], evening: [0, 0] }
const city = (name, slots = {}, more = {}) => ({ name, pincode: '800001', orders: 10, second: 0, need: 0, silent: 0, rescued: 0, broken: 0, reasons: {}, slots: { ...none, ...slots }, ...more })
const patna = city('Patna', { morning: [20, 2], evening: [20, 15] }), pune = city('Pune', { morning: [20, 1], evening: [20, 3] }, { pincode: '411001' })
const numbers = { contacted: 63, contacted_within_30_min: 46, answered: 21, rescued: 13, minutes_to_resolve_median: .4, double_bookings: 0, rupees_per_rescue: .01 }
const open = { booked: { came: 0, missed: 0, open: 13 } }

test('today: what waits, what it is worth, and quiet when nothing does', () => {
  assert.equal(say.today([city('Pune', {}, { need: 5 })], 2995), '5 orders need you, worth ₹2,995.')
  assert.equal(say.today([city('Pune', {}, { need: 1 })], 0), '1 order needs you.')
  assert.equal(say.today([city('Pune')], 0), 'Nothing needs you right now. The agent is handling every chat.')
  assert.equal(say.today([city('Pune')], 0, true), 'The agent is paused. Nothing needs you right now.')
  assert.equal(say.today([patna, pune], 0), '1 of 2 cities missed the goal of 70%. The weakest is Patna in the evening: 5 of 20 parcels came.')
})

test('promises: a percentage only from 5 answers, and the goal is reached or missed', () => {
  assert.match(say.promises([city('Pune')]), /^No customer has answered yet/)
  assert.equal(say.promises([city('Pune', { morning: [4, 1] })]), '3 of 4 promised parcels came. We show a percentage from 5 answers.')
  assert.equal(say.promises([patna, pune]), '74% of the promised parcels came. The goal of 70% is reached. The evening is the weakest time, with 55%. 1 of 2 cities missed the goal.')
  assert.equal(say.promises([city('Pune', { morning: [10, 3] })]), '70% of the promised parcels came. The goal of 70% is reached.')
  assert.match(say.promises([city('Pune', { morning: [10, 4] })]), /The goal of 70% is missed/)
})

test('cities: the map, the list and one city', () => {
  assert.equal(say.map([patna, pune, city('Gaya')]), 'One square is one city. 1 missed the goal. 1 has too few answers.')
  assert.equal(say.list([patna, pune]), 'The weakest is Patna in the evening: 5 of 20 parcels came.')
  assert.match(say.list([pune]), /^Every city we can judge reached the goal/)
  assert.equal(say.list([city('Mumbai', {}, { orders: 239, rescued: 13 }), city('Patna')]), 'Most failed deliveries are in Mumbai: 239. 13 orders were rescued so far.')
  assert.equal(say.city(patna), 'The goal is missed. The weakest time is the evening: 5 of 20 came.')
  assert.match(say.city(city('Gaya')), /^No answers yet/)
  assert.equal(say.reasons({ CUSTOMER_NOT_REACHABLE: 116, ADDRESS_ISSUE: 47 }), 'Most often: nobody answered, 116 of 163.')
  assert.equal(say.reasons({ CUSTOMER_NOT_REACHABLE: 2, ADDRESS_ISSUE: 2 }), 'No single reason stands out.')
})

test('orders: one line for each list, and for a filter', () => {
  const counts = { desk: 5, silent: 42, active: 0, done: 14, tests: 201, rupees_waiting: 2995 }
  assert.equal(say.orders('desk', counts, 5, false), '5 orders need you, worth ₹2,995. All are within the 2-hour goal.')
  assert.equal(say.orders('desk', { ...counts, desk: 0 }, 0, false), 'Nobody is waiting for you. The agent is handling every chat.')
  assert.match(say.orders('silent', counts, 42, false), /^42 customers did not answer/)
  assert.equal(say.orders('active', counts, 0, false), 'No chat is open right now.')
  assert.equal(say.orders('desk', counts, 1, true), '1 order matches what you picked. The most urgent is on top.')
  assert.equal(say.orders('desk', counts, 5, false, 'value'), '5 orders need you, worth ₹2,995. All are within the 2-hour goal.')
  assert.equal(say.orders('desk', { ...counts, late: 2 }, 5, false), '5 orders need you, worth ₹2,995. 2 are over the 2-hour goal.')
  assert.equal(say.orders('', counts, 512, false, 'newest'), '512 orders with a chat. You see the first 300. The newest is on top.')
  assert.equal(say.orders('desk', counts, 0, true), 'No order matches what you picked.')
  assert.equal(say.orders('desk', {}, null, false), 'Counting…')
})

test('the four numbers above the orders, and the time left', () => {
  const now = Date.parse('2026-12-24T12:00:00Z'), counts = { desk: 5, silent: 42, active: 3, done: 14, late: 2, rupees_waiting: 1995, oldest: '2026-12-24T09:20:00Z' }
  assert.deepEqual(say.keyNumbers(counts, numbers, now), [['Need you', '5', 'Of 64 orders', false], ['Over the 2-hour goal', '2', 'The oldest failed 2 h 40 min ago', true], ['Value waiting', '₹1,995', 'Cash on delivery', false], ['Usual time to fix', '< 1 min', 'Goal: under 2 hours', false]])
  assert.equal(say.keyNumbers({ desk: 0, late: 0, oldest: null }, null, now)[1][2], 'Nobody is waiting')
  assert.deepEqual([120, 25, 65, -40, -1300, -4000].map(say.untilGoal), ['2 h left', '25 min left', '1 h 5 min left', '40 min over', '21 h over', '2 days over'])
})

test('results: rescued, the flow, the speed and the goals', () => {
  assert.equal(say.results(numbers, open), '13 of 21 customers who answered were rescued (62%). 42 have not answered.')
  assert.equal(say.results({ ...numbers, contacted: 0, answered: 0, rescued: 0 }, open), 'No customer has answered yet.')
  assert.equal(say.flow({ A: { booked: 13, silent: 42 }, B: { desk: 4 } }), 'Of 59 failed deliveries, 13 got a new delivery. The largest group is “no answer”, with 42.')
  assert.equal(say.speed([.3, .4, .5, 1, 3].map(m => ({ minutes: m }))), 'All 5 orders took less than 2 hours, which is the goal. Half took under a minute.')
  assert.match(say.speed([1, 2, 5, 90, 300].map(m => ({ minutes: m }))), /^1 of 5 orders took longer than the goal/)
  assert.equal(say.goals(numbers, open), '3 of 4 goals reached. Not reached: every customer messaged within 30 minutes (46 of 63).')
  assert.equal(say.goals({ ...numbers, contacted_within_30_min: 63 }, { booked: { came: 8, missed: 2, open: 0 } }), 'All 5 goals we can measure are reached.')
  assert.match(say.goals({ ...numbers, double_bookings: 1 }, open), /nobody booked twice \(1\)/)
  assert.equal(say.best([{ name: 'hi', chats: 10, rescued: 6 }, { name: 'ta', chats: 4, rescued: 4 }], { hi: 'Hindi' }), 'Works best for: Hindi, 6 of 10.')
})

test('tests: a bad result is said as plainly as a good one', () => {
  assert.equal(say.lab(30, { booked_twice: 17, not_booked: 0 }, { booked_twice: 0, not_booked: 0 }), 'With 30% failures, simple software sent 17 customers a second van and NDR Rescue sent nobody a second van.')
  assert.match(say.lab(30, { booked_twice: 17, not_booked: 0 }, { booked_twice: 1, not_booked: 2 }), /NDR Rescue sent 1 customer a second van. 2 bookings stayed open.$/)
  assert.match(say.tests({ crash: { booked_twice: 2 }, checker: { violations: 1 } }), /^2 customers were booked twice. 1 safety rule was broken.$/)
  assert.equal(say.others({ crash: { chats: 60, exactly_right: 60 }, messages: { all: { right: 92, missed: 9, wrong: 19 } } }), 'Right: 60 of 60 chats with our server killed, 92 of 120 messages we had never seen.')
  assert.equal(say.others({}), 'No test results here yet.')
  assert.equal(say.savings(10000), '700 fewer returns a month save ₹1,05,000 to ₹1,40,000.')
})

test('the same numbers always give the same words, and never a broken one', () => {
  const lines = () => { const w = sampleWeek(); return [say.today(w.cities, 0), say.promises(w.cities), say.map(w.cities), say.list(w.cities), say.results(null, w), say.flow(w.flow), say.speed(w.waits), ...w.cities.map(say.city), ...w.cities.map(c => say.reasons(c.reasons))] }
  assert.deepEqual(lines(), lines())
  const { booked, flow } = sampleWeek()
  assert.equal(booked.open, 0)
  assert.equal(Object.values(flow).reduce((n, led) => n + led.booked, 0), booked.came + booked.missed)
  for (const line of lines()) assert.doesNotMatch(line, /undefined|NaN|null|Infinity|^\s*$/)
})
