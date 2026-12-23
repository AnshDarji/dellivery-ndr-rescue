import { stateOf } from './town'

export const SLOTS = ['morning', 'afternoon', 'evening'] as const
export type Slot = typeof SLOTS[number]
/** How many customers answered after the promised time, and how many of them did not get the parcel. */
export type Answers = [asked: number, missed: number]
export interface CityStat {
  name: string; pincode: string | null; orders: number; second: number; need: number; rescued: number; broken: number
  reasons: Record<string, number>; slots: Record<Slot, Answers>
}
export interface Overview {
  orders: number; contacted: number; hours: number[]; reasons: Record<string, number>; flow: Record<string, Record<string, number>>; booked: { came: number; missed: number; open: number }; cities: CityStat[]
  visits: { came: number; nobody: number; not_received: number; unclear: number; no_answer: number }; demo_answers: number
}

export const GOAL = 70  // percent of promised parcels that should arrive; the client's own goal
const ENOUGH = 5  // with fewer answers a percentage would only mislead
export const enough = ([asked]: Answers) => asked >= ENOUGH
export const percent = ([asked, missed]: Answers) => Math.round(100 * (asked - missed) / asked)
/** The weakest time of day we can judge, or null while there are too few answers. */
export const weakest = (c: CityStat): Slot | null => SLOTS.filter(s => enough(c.slots[s])).sort((a, b) => percent(c.slots[a]) - percent(c.slots[b]))[0] ?? null
export const misses = (c: CityStat) => { const slot = weakest(c); return slot !== null && percent(c.slots[slot]) < GOAL }
/** All answers together, of the whole day or of one time of day. */
export function total(cities: CityStat[], slot?: Slot): Answers {
  const sum: Answers = [0, 0]
  for (const c of cities) for (const s of slot ? [slot] : SLOTS) { sum[0] += c.slots[s][0]; sum[1] += c.slots[s][1] }
  return sum
}

/** The first digit of a pincode is one of eight postal zones, so any number of cities falls into eight groups. */
export const ZONES = ['Delhi, Punjab', 'UP, Uttarakhand', 'Rajasthan, Gujarat', 'Maharashtra, MP', 'Karnataka, Andhra', 'Tamil Nadu, Kerala', 'Bengal, Assam', 'Bihar, Jharkhand', 'Pincode not known']
/** 0 to 7, or 8 when there is no pincode we know. */
export const zoneOf = (c: CityStat) => stateOf(c.pincode) ? Number(c.pincode![0]) - 1 : ZONES.length - 1

const NAMES = 'Patna 800,Sasaram 821,Gaya 823,Muzaffarpur 842,Ranchi 834,Dhanbad 826,Jamshedpur 831,Deoghar 814,Kolkata 700,Siliguri 734,Durgapur 713,Bhubaneswar 751,Puri 752,Cuttack 753,Guwahati 781,Shillong 793,Imphal 795,Aizawl 796,Kohima 797,Gangtok 737,Agartala 799,Itanagar 791,Delhi 110,Gurugram 122,Faridabad 121,Chandigarh 160,Ludhiana 141,Amritsar 143,Jalandhar 144,Shimla 171,Manali 175,Dharamshala 176,Jammu 180,Srinagar 190,Leh 194,Lucknow 226,Kanpur 208,Varanasi 221,Prayagraj 211,Agra 282,Meerut 250,Noida 201,Bareilly 243,Gorakhpur 273,Dehradun 248,Haridwar 249,Nainital 263,Jaipur 302,Jodhpur 342,Udaipur 313,Jaisalmer 345,Bikaner 334,Kota 324,Ajmer 305,Ahmedabad 380,Surat 395,Vadodara 390,Rajkot 360,Bhuj 370,Jamnagar 361,Mumbai 400,Pune 411,Nagpur 440,Nashik 422,Kolhapur 416,Solapur 413,Panaji 403,Indore 452,Bhopal 462,Gwalior 474,Jabalpur 482,Ujjain 456,Raipur 492,Bilaspur 495,Hyderabad 500,Warangal 506,Vijayawada 520,Visakhapatnam 530,Tirupati 517,Kurnool 518,Bengaluru 560,Mysuru 570,Mangaluru 575,Hubballi 580,Belagavi 590,Kalaburagi 585,Chennai 600,Puducherry 605,Madurai 625,Coimbatore 641,Tiruchirappalli 620,Salem 636,Ooty 643,Kochi 682,Kozhikode 673,Thiruvananthapuram 695,Thrissur 680,Kannur 670,Alappuzha 688'
const LARGE = ['110', '122', '201', '380', '400', '411', '500', '560', '600', '700'], HARD: Record<string, [Slot, number]> = {
  Patna: ['evening', .75], Guwahati: ['evening', .6], Kanpur: ['evening', .52], Siliguri: ['evening', .55], Ranchi: ['evening', .44], Kota: ['evening', .42], Imphal: ['afternoon', .5], Salem: ['evening', .4], Bhuj: ['morning', .43],
}
const REASONS: [string, number][] = [['CUSTOMER_NOT_REACHABLE', .38], ['ADDRESS_ISSUE', .23], ['FUTURE_DELIVERY_REQUESTED', .14], ['CUSTOMER_REFUSED', .13], ['COD_NOT_READY', .12]]
const HOURS = [12, 22, 31, 28, 24, 26, 29, 34, 43, 58, 61, 32, 12]  // from 9 in the morning

/** An invented week in 312 places, to show that the pages hold up when the courier grows. Made in the browser, never saved, never mixed with real numbers. */
export function sampleWeek(): Overview {
  let seed = 23
  const dice = () => (seed = seed * 16807 % 2147483647) / 2147483647
  const places = NAMES.split(',').map(x => { const [name, pin] = x.split(' '); return { name, pin } }), taken = new Set(places.map(p => p.pin))
  for (let zone = 1; zone <= 8; zone++) for (let n = 0, want = [38, 48, 42, 46, 44, 42, 30, 22][zone - 1] - places.filter(p => +p.pin[0] === zone).length; n < 100 && want > 0; n++) {
    const pin = `${zone}${String(n * 37 % 100).padStart(2, '0')}`
    if (!taken.has(pin) && stateOf(`${pin}001`)) { places.push({ name: `Pincode ${pin} 001`, pin }); taken.add(pin); want-- }
  }
  const cities = places.map(({ name, pin }, i): CityStat => {
    const size = LARGE.includes(pin) ? 58 : i < 99 && i % 4 === 0 ? 21 : 7, small = !HARD[name] && size === 7 && dice() < .12
    const slots = Object.fromEntries(SLOTS.map((slot, k) => {
      const asked = small ? Math.floor(dice() * 4) : Math.max(5, Math.round(size * (.7 + dice() * .7))), hard = HARD[name]?.[0] === slot
      return [slot, [asked, hard ? Math.round(asked * HARD[name][1]) : Math.min(Math.floor(asked * .28), Math.round(asked * [.07, .13, .2][k] * (.5 + dice())))]]
    })) as Record<Slot, Answers>
    const all = SLOTS.reduce((n, s) => n + slots[s][0], 0), broken = SLOTS.reduce((n, s) => n + slots[s][1], 0), orders = Math.round(all * 1.6) + 1
    return { name, pincode: `${pin}001`, orders, second: Math.round(orders * .3), need: broken, rescued: all - broken, broken, slots, reasons: Object.fromEntries(REASONS.map(([r, share]) => [r, Math.round(orders * share)])) }
  })
  const orders = cities.reduce((n, c) => n + c.orders, 0), [asked, missed] = total(cities), weight = HOURS.reduce((a, b) => a + b)
  return {
    orders, contacted: orders, flow: {}, booked: { came: 0, missed: 0, open: 0 }, demo_answers: 0, visits: { came: asked - missed, nobody: missed, not_received: 0, unclear: 0, no_answer: 0 },
    hours: Array.from({ length: 24 }, (_, h) => Math.round(orders * (HOURS[h - 9] ?? 0) / weight)), reasons: Object.fromEntries(REASONS.map(([r, share]) => [r, Math.round(orders * share)])),
    cities: cities.sort((a, b) => b.broken - a.broken || b.orders - a.orders),
  }
}
