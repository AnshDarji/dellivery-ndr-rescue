// The line under every title: what the numbers say right now.
// One function for each view. Numbers go in, plain words come out. No AI, no clock and no chance in here,
// so the same numbers always give the same words, and test/summary.test.mjs can check each one.
import { REASONS, rupees } from './api.ts'
import { type Answers, type CityStat, GOAL, type Overview, SLOTS, type Slot, ZONES, enough, misses, percent, total, weakest, zoneOf } from './cities.ts'

export interface Group { name: string; chats: number; rescued: number }
export interface Numbers {
  contacted: number; contacted_within_30_min: number; answered: number; resolved: number; rescued: number
  minutes_to_resolve_median: number | null; minutes_to_resolve_p90: number | null; double_bookings: number
  rupees_per_rescue: number | null; nobody_came: number; return_cost_avoided_at_most: number; groups: Record<string, number>
  by_reason: Group[]; by_language: Group[]; where: { desk: number; silent: number }; needs_team: number; visits: Overview['visits']
  days: { date: string; contacted: number; fast: number; rescued: number; minutes: number | null }[]
}
export interface Side { booked_once: number; booked_twice: number; not_booked: number }

const number = (n: number) => n.toLocaleString('en-IN')
/** "1 order", "5 orders" */
const count = (n: number, one: string, many = `${one}s`) => `${number(n)} ${n === 1 ? one : many}`
const join = (...parts: (string | false | null | undefined)[]) => parts.filter(Boolean).join(' ')
export const minutes = (m: number | null) => m === null ? 'none yet' : m < 1 ? '< 1 min' : m < 90 ? `${Math.round(m)} min` : `${(m / 60).toFixed(1)} h`

/** The weakest city and time of day, of those we can judge. */
function weakestPlace(cities: CityStat[]): [CityStat, Slot] | null {
  const judged = cities.flatMap(c => { const slot = weakest(c); return slot ? [[c, slot] as [CityStat, Slot]] : [] })
  return judged.sort(([a, s], [b, t]) => percent(a.slots[s]) - percent(b.slots[t]) || b.slots[t][1] - a.slots[s][1])[0] ?? null
}
const place = ([c, slot]: [CityStat, Slot]) => `${c.name} in the ${slot}: ${c.slots[slot][0] - c.slots[slot][1]} of ${c.slots[slot][0]} parcels came.`

/** Today: what waits for a person. */
export function today(cities: CityStat[], worth: number, paused = false): string {
  const need = cities.reduce((n, c) => n + c.need, 0), bad = cities.filter(misses), worst = weakestPlace(bad)
  return join(paused && 'The agent is paused.',
    worst && `${bad.length} of ${count(cities.length, 'city', 'cities')} missed the goal of ${GOAL}%. The weakest is ${place(worst)}`,
    need > 0 && !(worst && !worth) &&  // the sample has no order values, so there the cities say it all
      `${count(need, 'order needs', 'orders need')} you${worth ? `, worth ${rupees(worth)}` : ''}.`,
    !need && !worst && `Nothing needs you right now.${paused ? '' : ' The agent is handling every chat.'}`)
}

/** Cities, and the dial on Today: did the promised parcels come? */
export function promises(cities: CityStat[]): string {
  const all = total(cities), [asked, missed] = all, bad = cities.filter(misses).length
  if (!asked) return 'No customer has answered yet, so we cannot say how many parcels came.'
  if (!enough(all)) return `${asked - missed} of ${count(asked, 'promised parcel')} came. We show a percentage from 5 answers.`
  const p = percent(all), times = SLOTS.map(s => [s, total(cities, s)] as const).filter(([, a]) => a[0] >= 20).sort((a, b) => percent(a[1]) - percent(b[1]))
  const low = times[0], high = times.at(-1)
  return join(`${p}% of the promised parcels came. The goal of ${GOAL}% is ${p >= GOAL ? 'reached' : 'missed'}.`,
    low && high && percent(high[1]) - percent(low[1]) > 10 && `The ${low[0]} is the weakest time, with ${percent(low[1])}%.`,
    cities.length > 1 && bad > 0 && `${bad} of ${number(cities.length)} cities missed the goal.`)
}

/** The map of squares. */
export function map(cities: CityStat[]): string {
  const bad = cities.filter(misses), few = cities.filter(c => weakest(c) === null).length
  const zones = ZONES.map((name, z) => [name, bad.filter(c => zoneOf(c) === z).length] as const).sort((a, b) => b[1] - a[1])
  return join('One square is one city.', bad.length ? `${number(bad.length)} missed the goal.${zones[0][1] > zones[1][1] && zones[0][1] > 1 ? ` ${zones[0][0]} has the most: ${zones[0][1]}.` : ''}` : 'None missed the goal.',
    few > 0 && `${number(few)} ${few === 1 ? 'has' : 'have'} too few answers.`)
}

/** The list of cities. */
export function list(cities: CityStat[]): string {
  const worst = weakestPlace(cities)
  if (worst) return `${misses(worst[0]) ? 'The weakest is' : 'Every city we can judge reached the goal. The lowest is'} ${place(worst)}`
  const [first, second] = [...cities].sort((a, b) => b.orders - a.orders)
  if (!first) return 'No orders yet.'
  const rescued = cities.reduce((n, c) => n + c.rescued, 0)
  return join(first.orders > (second?.orders ?? 0) && `Most failed deliveries are in ${first.name}: ${number(first.orders)}.`, `${count(rescued, 'order was', 'orders were')} rescued so far.`)
}

/** One city: did the parcels come? */
export function city(c: CityStat): string {
  const [asked, missed] = total([c]), slot = weakest(c)
  if (!asked) return 'No answers yet. We ask every customer once, after the promised time.'
  if (!slot) return `${asked - missed} of ${asked} came. Too few answers to judge a time of the day.`
  return `${misses(c) ? 'The goal is missed' : 'The goal is reached'}. The weakest time is the ${slot}: ${c.slots[slot][0] - c.slots[slot][1]} of ${c.slots[slot][0]} came.`
}

/** Why deliveries fail. */
export function reasons(all: Record<string, number>): string {
  const rows = Object.entries(all).sort((a, b) => b[1] - a[1]), sum = rows.reduce((n, [, k]) => n + k, 0)
  if (!sum) return 'No failed deliveries yet.'
  if (rows[1]?.[1] === rows[0][1]) return 'No single reason stands out.'
  return `Most often: ${(REASONS[rows[0][0]] ?? rows[0][0]).toLowerCase()}, ${number(rows[0][1])} of ${number(sum)}.`
}

const ON_TOP: Record<string, string> = { urgent: 'The most urgent is on top.', newest: 'The newest is on top.', oldest: 'Who waits longest is on top.', value: 'The highest value is on top.', value_low: 'The lowest value is on top.', city: 'Sorted by city.' }
/** Orders: one line for the list that is open. */
export function orders(view: string, counts: Record<string, number>, shown: number | null, filtered: boolean, sort = 'urgent'): string {
  const n = counts[view]
  if (filtered) return shown === null ? 'Looking for them…' : shown ? `${count(shown, 'order matches', 'orders match')} what you picked. ${ON_TOP[sort]}` : 'No order matches what you picked.'
  if (view === '') return shown === null ? 'Counting…' : `${count(shown, 'order')} with a chat. ${shown > 300 ? 'You see the first 300. ' : ''}${ON_TOP[sort]}`
  if (n === undefined) return 'Counting…'
  switch (view) {
    case 'desk': return n ? `${count(n, 'order needs', 'orders need')} you${counts.rupees_waiting ? `, worth ${rupees(counts.rupees_waiting)}` : ''}. ${counts.late ? `${number(counts.late)} ${counts.late === 1 ? 'is' : 'are'} over the 2-hour goal.` : 'All are within the 2-hour goal.'}` : 'Nobody is waiting for you. The agent is handling every chat.'
    case 'silent': return n ? `${count(n, 'customer')} did not answer our message and one reminder. Phone them from your calling system when there is time.` : 'No customer is left waiting for a phone call.'
    case 'active': return n ? `The agent is talking to ${count(n, 'customer')}. You do not have to do anything.` : 'No chat is open right now.'
    case 'done': return `${count(n, 'order is', 'orders are')} finished. Nothing is left to do.`
    default: return `${count(n, 'chat')} from tests. They are not your work.`
  }
}

/** "25 min left", "1 h 5 min left", "21 h over" */
export function untilGoal(minutes: number): string {
  const m = Math.abs(minutes), long = m >= 2880 ? `${Math.floor(m / 1440)} days` : m >= 600 ? `${Math.floor(m / 60)} h` : m >= 60 ? `${Math.floor(m / 60)} h${m % 60 ? ` ${m % 60} min` : ''}` : `${m} min`
  return `${long} ${minutes < 0 ? 'over' : 'left'}`
}
/** The four numbers above the orders: name, number, what it means, and whether it is bad news. */
export function keyNumbers(counts: Record<string, number | string | null> | null, n: Numbers | null, now: number): [string, string, string, boolean][] {
  const c = (key: string) => Number(counts?.[key] ?? 0), oldest = counts?.oldest ? Math.round((now - Date.parse(String(counts.oldest))) / 60000) : 0, all = c('desk') + c('silent') + c('active') + c('done')
  if (!counts) return ['Need you', 'Over the 2-hour goal', 'Value waiting', 'Usual time to fix'].map(name => [name, '…', ' ', false])
  return [['Need you', number(c('desk')), `Of ${count(all, 'order')}`, false],
    ['Over the 2-hour goal', number(c('late')), c('desk') ? `The oldest failed ${untilGoal(oldest).replace(' left', '')} ago` : 'Nobody is waiting', c('late') > 0],
    ['Value waiting', rupees(c('rupees_waiting')), 'Cash on delivery', false],
    ['Usual time to fix', minutes(n?.minutes_to_resolve_median ?? null), 'Goal: under 2 hours', (n?.minutes_to_resolve_median ?? 0) >= GOAL_MINUTES]]
}

/** Results: the whole page. */
export function results(n: Numbers | null, { booked }: Pick<Overview, 'booked'>): string {
  const asked = booked.came + booked.missed, silent = n ? n.contacted - n.answered : 0
  return join(n && (n.answered ? `${number(n.rescued)} of ${count(n.answered, 'customer')} who answered ${n.rescued === 1 ? 'was' : 'were'} rescued${n.answered >= 5 ? ` (${Math.round(100 * n.rescued / n.answered)}%)` : ''}.` : 'No customer has answered yet.'),
    silent > 0 && `${number(silent)} ${silent === 1 ? 'has' : 'have'} not answered.`,
    asked > 0 && `${number(booked.came)} of ${count(asked, 'new delivery', 'new deliveries')} came.`)
}

export const LED: [string, string][] = [['booked', 'New delivery booked'], ['online', 'Pays online'], ['address', 'Address fixed'], ['returned', 'Sent back'], ['desk', 'With your team, not booked'], ['silent', 'No answer'], ['waiting', 'Waiting for a reply'], ['stopped', 'Said STOP'], ['other', 'Closed without a booking']]
/** What happened to every failed delivery. */
export function flow(all: Overview['flow']): string {
  const sums = LED.map(([key, name]) => [key, name, Object.values(all).reduce((n, led) => n + (led[key] ?? 0), 0)] as const).sort((a, b) => b[2] - a[2])
  const sum = sums.reduce((n, [, , k]) => n + k, 0), booked = sums.find(([key]) => key === 'booked')![2], [key, name, most] = sums[0]
  return join(`Of ${count(sum, 'failed delivery', 'failed deliveries')}, ${number(booked)} got a new delivery.`, key !== 'booked' && most > sums[1][2] && `The largest group is “${name.toLowerCase()}”, with ${number(most)}.`)
}

export const GOAL_MINUTES = 120
/** How fast an order is fixed. */
export function speed(waits: Overview['waits']): string {
  const all = waits.map(w => w.minutes).sort((a, b) => a - b), slow = all.filter(m => m > GOAL_MINUTES).length, middle = all[Math.floor(all.length / 2)]
  return `${slow ? `${number(slow)} of ${count(all.length, 'order')} took longer than the goal of 2 hours.` : all.length === 1 ? 'The one order so far took less than 2 hours, which is the goal.' : `All ${number(all.length)} orders took less than 2 hours, which is the goal.`}${all.length < 5 ? '' : middle < 1 ? ' Half took under a minute.' : ` Half took less than ${minutes(middle)}.`}`
}

/** The client's own goals, each one either reached or not. A goal without enough answers is not counted. */
export function goals(n: Numbers, { booked }: Pick<Overview, 'booked'>): string {
  const visits: Answers = [booked.came + booked.missed, booked.missed]
  const judged: [string, boolean][] = []
  if (n.contacted) judged.push([`every customer messaged within 30 minutes (${number(n.contacted_within_30_min)} of ${number(n.contacted)})`, n.contacted_within_30_min === n.contacted], [`nobody booked twice (${n.double_bookings})`, n.double_bookings === 0])
  if (n.minutes_to_resolve_median !== null) judged.push([`fixed in under 2 hours (${minutes(n.minutes_to_resolve_median)})`, n.minutes_to_resolve_median < GOAL_MINUTES])
  if (n.rupees_per_rescue !== null) judged.push([`AI cost under ₹10 for each rescue (${rupees(n.rupees_per_rescue)})`, n.rupees_per_rescue < 10])
  if (enough(visits)) judged.push([`${GOAL}% of the promised parcels come (${percent(visits)}%)`, percent(visits) >= GOAL])
  if (!judged.length) return 'Nothing to measure yet.'
  const missed = judged.filter(([, ok]) => !ok).map(([name]) => name)
  return missed.length ? `${judged.length - missed.length} of ${judged.length} goals reached. Not reached: ${missed.join('; ')}.` : `All ${judged.length} goals we can measure are reached.`
}

/** Where the agent works best, only from groups with 5 chats or more. */
export function best(groups: Group[], names: Record<string, string>): string {
  const rows = groups.filter(g => g.chats >= 5).sort((a, b) => b.rescued / b.chats - a.rescued / a.chats), [first, second] = rows
  if (!first?.rescued) return 'Too few rescued orders to compare.'
  if (second && second.rescued / second.chats === first.rescued / first.chats) return 'No group stands out.'
  return `Works best for: ${names[first.name] ?? first.name}, ${first.rescued} of ${first.chats}.`
}

/** The live test with a courier system that fails. */
export function lab(rate: number, simple: Side, ours: Side): string {
  const twice = (s: Side) => s.booked_twice ? `sent ${count(s.booked_twice, 'customer')} a second van` : 'sent nobody a second van'
  return join(`With ${rate}% failures, simple software ${twice(simple)} and NDR Rescue ${twice(ours)}.`, ours.not_booked > 0 && `${count(ours.not_booked, 'booking')} stayed open.`)
}

export interface Report {
  chats?: { all: { right: number; total: number }; by_language: Record<string, { right: number; total: number }> }
  messages?: Record<string, { right: number; missed: number; wrong: number }>; reader?: string
  crash?: { chats: number; kills: number; seconds: number; exactly_right: number; booked_twice: number }
  checker?: { states: number; depth: number; violations: number }
}
/** The Tests page. */
export function tests({ crash, checker, messages }: Report): string {
  const m = messages?.all
  return join(crash && (crash.booked_twice ? `${count(crash.booked_twice, 'customer was', 'customers were')} booked twice.` : 'Nobody was booked twice, even when our server was killed.'),
    checker && (checker.violations ? `${count(checker.violations, 'safety rule was', 'safety rules were')} broken.` : 'No safety rule was broken.'),
    m && `${m.wrong} of ${m.right + m.missed + m.wrong} new messages were read wrongly on the first try.`)
}

/** The other tests, side by side. */
export function others({ chats, crash, messages }: Report): string {
  const m = messages?.all, score = (right: number, of: number, what: string) => `${number(right)} of ${number(of)} ${what}`
  const all = [chats && score(chats.all.right, chats.all.total, 'chats we knew'), crash && score(crash.exactly_right, crash.chats, 'chats with our server killed'), m && score(m.right, m.right + m.missed + m.wrong, 'messages we had never seen')].filter(Boolean)
  return all.length ? `Right: ${all.join(', ')}.` : 'No test results here yet.'
}

/** The savings slider: only the client's own numbers, returns from 31% to 24% and 150 to 200 rupees for each return. */
export const savings = (cashOrders: number) => { const fewer = Math.round(cashOrders * .07); return `${number(fewer)} fewer returns a month save ${rupees(fewer * 150)} to ${rupees(fewer * 200)}.` }
