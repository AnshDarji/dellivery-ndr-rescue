// Every town draws itself from its pincode. Nobody draws a city by hand, so the next city looks as good as the first.
// The first digits decide the land (sea, hills, desert, river or plains) and the size. A fixed "dice roll" from the
// pincode picks the buildings, so the same town always looks the same.
type Land = 'coast' | 'hills' | 'desert' | 'river' | 'plain'
const COAST = ['36', '40', '53', '57', '58', '60', '67', '68', '69', '75', '76', '74', '79'], HILLS = ['17', '18', '19', '24', '26', '73', '78', '64'], DRY = ['30', '31', '32', '33', '34', '37', '38', '51', '58'], RIVER = ['11', '20', '21', '22', '28', '39', '48', '52', '62', '70', '71', '75', '80', '81', '82', '78', '23']
const OWN: Record<string, Land> = { '403': 'coast', '605': 'coast', '793': 'hills', '795': 'hills', '796': 'hills', '797': 'hills', '791': 'hills', '737': 'hills', '734': 'hills', '144': 'plain', '781': 'river', '248': 'hills', '249': 'river', '452': 'plain', '581': 'plain', '580': 'plain', '570': 'plain', '395': 'river', '390': 'river', '751': 'river', '753': 'river', '700': 'river', '641': 'plain', '636': 'plain', '799': 'plain', '243': 'plain', '242': 'plain', '244': 'plain', '185': 'hills', '421': 'plain' }
const landOf = (pin: string): Land => { const two = pin.slice(0, 2); return OWN[pin.slice(0, 3)] ?? (HILLS.includes(two) ? 'hills' : DRY.includes(two) ? 'desert' : COAST.includes(two) ? 'coast' : RIVER.includes(two) ? 'river' : 'plain') }
const METRO = ['110', '122', '201', '380', '400', '411', '500', '560', '600', '700']
const LARGE = ['121', '141', '160', '208', '226', '302', '390', '395', '440', '452', '462', '530', '641', '682', '695', '751', '781', '800', '831', '834']
const sizeOf = (pin: string) => METRO.includes(pin.slice(0, 3)) ? 2 : LARGE.includes(pin.slice(0, 3)) ? 1 : 0
const N = '#0b1f4b', A = '#dfe9ff', B = '#a9c4ff', C = '#6d97f3', D = '#2f5fd8', G = '#ffc93c'
const luck = (pin: string) => { let s = 7; for (const c of pin) s = (s * 31 + c.charCodeAt(0) * 97) % 2147483647; return () => (s = s * 16807 % 2147483647) / 2147483647 }
const r = (x: number, y: number, w: number, h: number, f: string) => `<rect x="${x.toFixed(1)}" y="${(-y - h).toFixed(1)}" width="${w.toFixed(1)}" height="${h.toFixed(1)}" fill="${f}"/>`
const p = (d: string, f = 'none', more = '') => `<path d="${d}" fill="${f}" ${more}/>`
const win = (x: number, y: number, w: number, h: number, cols: number, rows: number, lit: number, f = D) => { let o = ''; const gx = w / cols, gy = h / rows; for (let i = 0; i < cols; i++) for (let j = 0; j < rows; j++) o += `<rect x="${(x + gx * i + gx * .24).toFixed(1)}" y="${(-y - gy * j - gy * .74).toFixed(1)}" width="${(gx * .52).toFixed(1)}" height="${(gy * .5).toFixed(1)}" fill="${(i + j * cols) === lit ? G : f}" stroke="none"/>`; return o }
type Part = [number, (x: number, k: () => number, f: string) => string] // width, drawing on y = 0
const P: Record<string, Part> = {
  house: [22, (x, k, f) => r(x, 0, 22, 15, f) + p(`M${x - 3} -15L${x + 11} -27L${x + 25} -15z`, D) + r(x + 8, 0, 6, 9, k() > .5 ? G : D)],
  hut: [20, (x, _, f) => r(x, 0, 20, 12, f) + p(`M${x - 4} -12L${x + 10} -31L${x + 24} -12z`, D) + r(x + 7, 0, 6, 8, G)],
  flat: [18, (x, k, f) => { const h = 34 + Math.floor(k() * 3) * 9; return r(x, 0, 18, h, f) + win(x, 3, 18, h - 5, 2, Math.round(h / 9), Math.floor(k() * 6)) + r(x - 2, h, 22, 3, D) }],
  tower: [15, (x, k, f) => { const h = 54 + k() * 14; return p(`M${x} 0V${-h}L${x + 15} ${-h - 9}V0z`, f) + win(x, 3, 15, h - 6, 2, 7, Math.floor(k() * 12)) }],
  office: [24, (x, k, f) => { const h = 44 + k() * 14; return r(x, 0, 24, h, f) + win(x, 3, 24, h - 6, 3, 5, Math.floor(k() * 12)) + r(x + 7, h, 10, 6, B) + p(`M${x + 12} ${-h - 6}v-10`) }],
  clock: [13, (x, _, f) => r(x, 0, 13, 48, f) + r(x - 2, 48, 17, 4, D) + p(`M${x} -52L${x + 6.5} -65L${x + 13} -52z`, B) + `<circle cx="${x + 6.5}" cy="-39" r="4.4" fill="${G}"/>` + p(`M${x + 6.5} -39v-3m0 3h2`) + r(x + 3.5, 0, 6, 10, D)],
  tank: [22, (x, _, f) => p(`M${x + 3} 0L${x + 6} -28M${x + 19} 0L${x + 16} -28M${x + 4} -13h14M${x + 5} -13l12 -13M${x + 17} -13l-12 -13`) + p(`M${x} -28h22v-14q-11 -9 -22 0z`, f)],
  hall: [34, (x, _, f) => r(x, 0, 34, 20, f) + p(`M${x - 2} -20L${x + 17} -32L${x + 36} -20z`, B) + [4, 11, 19, 26].map(a => r(x + a, 0, 4, 16, D)).join('') + p(`M${x + 17} -32v-10l8 3l-8 3`, G)],
  shop: [26, (x, _, f) => r(x, 0, 26, 18, f) + p(`M${x - 2} -18h30l-3 8h-24z`, G) + p(`M${x + 6} -18l-1 8M${x + 13} -18v8M${x + 20} -18l1 8`) + r(x + 4, 0, 8, 7, D) + r(x + 15, 0, 7, 8, D)],
  mill: [34, (x, _, f) => p(`M${x} 0v-17l11 -8v8l11 -8v8l12 -8v25z`, f) + r(x + 26, 24, 5, 24, D) + win(x + 2, 3, 24, 9, 3, 1, 1)],
  light: [14, (x, _, f) => p(`M${x + 1} 0L${x + 3} -44h8L${x + 13} 0z`, f) + p(`M${x + 2} -14h10l-.6 -11h-8.800z`, D) + r(x + 2, 44, 10, 3, D) + r(x + 4, 47, 6, 7, G) + p(`M${x + 3} -54L${x + 7} -60L${x + 11} -54z`, D)],
  fort: [54, (x, _, f) => r(x, 0, 54, 23, f) + [0, 11, 22, 33, 44].map(a => r(x + a + 1, 23, 7, 5, f)).join('') + r(x - 3, 0, 14, 33, B) + r(x + 43, 0, 14, 33, B) + p(`M${x - 5} -33L${x + 4} -42L${x + 13} -33zM${x + 41} -33L${x + 50} -42L${x + 59} -33z`, D) + p(`M${x + 20} 0v-10a7 7 0 0 1 14 0v10z`, D)],
  bridge: [64, x => p(`M${x} -13Q${x + 14} -14 ${x + 16} -40Q${x + 32} 2 ${x + 48} -40Q${x + 50} -14 ${x + 64} -13`) + [23, 28, 32, 36, 41].map(a => p(`M${x + a} -13v${-(5 + Math.abs(a - 32) * 1.1).toFixed(1)}`)).join('') + r(x, 9, 64, 4, B) + r(x + 14, 0, 4, 42, C) + r(x + 46, 0, 4, 42, C)],
  arch: [44, x => p(`M${x} -13h44v13h-6a8 8 0 0 0 -16 0h-0a8 8 0 0 0 -16 0h-6z`, B) + r(x - 2, 13, 48, 4, D) + p(`M${x + 6} -17v-9M${x + 38} -17v-9`) + `<circle cx="${x + 6}" cy="-28" r="3" fill="${G}"/><circle cx="${x + 38}" cy="-28" r="3" fill="${G}"/>`],
  ghat: [40, (x, _, f) => r(x, 0, 40, 6, A) + r(x + 5, 6, 30, 6, B) + r(x + 10, 12, 20, 14, f) + p(`M${x + 7} -26L${x + 20} -40L${x + 33} -26z`, D) + r(x + 17, 12, 6, 9, G)],
  wind: [20, (x, k) => { const t = k() * 120; return p(`M${x + 9} 0L${x + 10} -46L${x + 11} 0z`, A) + [0, 120, 240].map(a => p(`M${x + 10} -46l2.500 -9l-2.500 -13l-2.500 13z`, '#fff', `transform="rotate(${(t + a).toFixed(0)} ${x + 10} -46)"`)).join('') }],
  palm: [16, x => p(`M${x + 7} 0Q${x + 10} -17 ${x + 7} -31`, 'none', 'stroke-width="3.600"') + [[-13, 3], [-10, -7], [0, -11], [11, -7], [13, 3]].map(([a, b]) => p(`M${x + 7} -31q${a * .5} ${b - 6} ${a} ${b}q${-a * .5} ${-b * .3 - 1} ${-a} ${-b}z`, C)).join('')],
  pine: [15, x => r(x + 6, 0, 3, 6, D) + p(`M${x} -5L${x + 7.5} -20L${x + 15} -5zM${x + 2} -15L${x + 7.5} -29L${x + 13} -15z`, C)],
  tree: [17, x => p(`M${x + 8.5} 0v-12`, 'none', 'stroke-width="3"') + `<circle cx="${x + 8.5}" cy="-18" r="8.500" fill="${C}"/>`],
  boat: [30, x => p(`M${x} -6h30q-4 9 -9 9h-13q-6 0 -8 -9z`, '#fff') + p(`M${x + 15} -8v-24l12 20z`, G)],
}
const KIT: Record<Land, string[]> = { coast: ['light', 'house', 'palm', 'flat', 'palm', 'shop', 'tank', 'clock', 'boat'], hills: ['hut', 'pine', 'hut', 'pine', 'clock', 'house', 'pine', 'hall'], desert: ['fort', 'house', 'tank', 'shop', 'wind', 'palm', 'flat', 'clock'], river: ['house', 'tree', 'flat', 'arch', 'shop', 'tree', 'clock', 'hall', 'ghat', 'bridge', 'boat', 'hut'], plain: ['house', 'tree', 'tank', 'shop', 'mill', 'flat', 'clock', 'wind', 'hall', 'tree'] }
const FIRST: Record<Land, string[]> = { coast: ['light', 'palm'], hills: ['hut', 'pine'], desert: ['fort'], river: ['bridge', 'arch', 'ghat', 'boat', 'ghat'], plain: ['tank', 'mill', 'clock', 'hall', 'wind'] }

function row(pin: string, width: number, size: number, wide: boolean, gap = wide ? 20 : 4): string {
  const k = luck(pin), land = landOf(pin), big = size > 1 ? ['tower', 'office', 'flat'] : size > 0 ? ['flat', 'office'] : [], first = FIRST[land][Math.floor(k() * FIRST[land].length)]
  const bag = [...KIT[land], ...big, ...(size > 1 ? big : [])]; let list: string[] = [], used = 0; const add = (n: string) => { list.push(n); used += P[n][0] + gap }
  add(first); if (size) add(big[0]); if (size > 1 && !wide && used < 66) add('office')
  for (let i = 0; i < 260; i++) { const n = bag[Math.floor(k() * bag.length)]; if (list.slice(wide ? -4 : -1).includes(n) || (list.includes(n) && !wide) || (['fort', 'bridge', 'arch', 'ghat', 'light', 'clock', 'wind', 'tank'].includes(n) && (list.includes(n) && list.lastIndexOf(n) > list.length - 9 || !wide))) continue; if (used + P[n][0] <= width) add(n) }
  if (!wide && k() > .5) list = [...list.slice(1), list[0]]
  let x = -(used - gap) / 2; return list.map(n => { const s = P[n][1](x, k, [A, B, C, '#fff'][Math.floor(k() * 3.4)]); x += P[n][0] + gap; return s }).join('')
}
const back = (pin: string, w: number): string => { const k = luck(pin + 'b'), land = landOf(pin), h = w / 2; let o = ''
  if (land === 'hills') for (let x = -h - 10; x < h; x += 34) { const snow = ['17', '18', '19', '24', '26'].includes(pin.slice(0, 2)) || pin.startsWith('737'), t = snow ? 50 + k() * 30 : 34 + k() * 22; o += !snow ? p(`M${x - 14} 0Q${x + 4} ${-t} ${x + 22} ${-t}T${x + 58} 0z`, k() > .5 ? B : '#c3d6ff') : p(`M${x - 8} 0L${x + 22} ${-t}L${x + 56} 0z`, B) + p(`M${x + 22} ${-t}l-8 ${t * .27}l5 -2l4 5l4 -5l6 2z`, '#fff') }
  else if (land === 'desert') o = p(`M${-h - 9} 0Q${-h * .5} -24 ${-h * .1} -9T${h + 9} -15V0z`, '#ffe08f', 'stroke="none"')
  else if (land !== 'coast') for (let x = -h - 8; x < h; x += 46) o += p(`M${x - 14} 0q32 ${-28 - k() * 22} 74 0z`, B, 'stroke="none" opacity=".75"')
  return o }
const front = (pin: string, w: number): string => { const land = landOf(pin), h = w / 2 + 12, wave = (y: number) => { let d = `M${-h} ${y}`; for (let x = -h; x < h; x += 14) d += 'q3.500 -4.500 7 0t7 0'; return d }
  return land === 'coast' || land === 'river' ? p(`M${-h} 0H${h}V40H${-h}z`, land === 'coast' ? '#4b7cf0' : '#7ba3fa') + p(wave(8) + wave(16), 'none', 'stroke="#fff" stroke-width="1.700" opacity=".8"') : p(`M${-h} 0H${h}V40H${-h}z`, land === 'desert' ? '#ffd86f' : land === 'hills' ? '#8fb2ff' : '#7ba3fa') + p(`M${-h} 9H${h}`, 'none', 'stroke="#fff" stroke-width="1.700" stroke-dasharray="7 6" opacity=".85"') }
const SKY: Record<Land, string> = { coast: '#e6f1ff', hills: '#edf3ff', desert: '#fff4d3', river: '#e3edff', plain: '#e9f0ff' }
// The safety net: a city we have not planned for, or an order with no usable pincode, gets this one picture.
const KNOWN = '11 12 13 14 15 16 17 18 19 20 21 22 23 24 25 26 27 28 30 31 32 33 34 36 37 38 39 40 41 42 43 44 45 46 47 48 49 50 51 52 53 56 57 58 59 60 61 62 63 64 67 68 69 70 71 72 73 74 75 76 77 78 79 80 81 82 83 84 85'.split(' ')
const planned = (pin: string) => /^[1-8]\d{5}$/.test(pin) && KNOWN.includes(pin.slice(0, 2))
const pinMark = (s = 1) => `<g transform="scale(${s})"><ellipse cx="0" cy="1" rx="15" ry="4" fill="#2f5fd8" stroke="none" opacity=".45"/>` + p('M0 0C-9 -15 -25 -27 -25 -45A25 25 0 0 1 25 -45C25 -27 9 -15 0 0z', D) + `<circle cx="0" cy="-45" r="17.500" fill="#fff"/>` + p('M-10 -50L0 -55L10 -50V-39.500L0 -34.500L-10 -39.500z', G) + p('M-10 -50L0 -45L10 -50M0 -45V-34.500') + '</g>'
const softHills = (w: number) => { let o = ''; for (let x = -w / 2 - 20; x < w / 2; x += 58) o += p(`M${x - 16} 0q38 -30 88 0z`, B, 'stroke="none" opacity=".75"'); return o }
const ANY = `<g stroke="${N}" stroke-width="1.700" stroke-linejoin="round" stroke-linecap="round" fill="none">`
const anyBadge = `<svg viewBox="-50 -84 100 100" aria-hidden="true"><rect x="-50" y="-84" width="100" height="100" fill="#e9f0ff"/><circle cx="34" cy="-66" r="8" fill="${G}"/>${ANY}${softHills(100)}${front('250001', 100)}${p('M-50 0H50')}${pinMark()}</g></svg>`
const anyWide = (w: number) => `${ANY}${softHills(w)}${front('250001', w)}${p(`M${-w / 2 - 12} 0H${w / 2 + 12}`)}${[-.42, -.3, -.17, .19, .31, .43].map((f, i) => P[i % 2 ? 'tree' : 'house'][1](w * f, () => .6, [A, C, B][i % 3])).join('')}${pinMark(1.15)}</g>`

/** One picture for a whole city: the first three digits are the sorting district, so 400013 and 400058 are both Mumbai. */
const whole = (pin: string | null | undefined) => pin && planned(pin) ? `${pin.slice(0, 3)}001` : null
const line = (width: number, inside: string) => `<g stroke="${N}" stroke-width="${width}" stroke-linejoin="round" stroke-linecap="round" fill="none">${inside}</g>`

/** The small square picture that stands next to a town's name. */
export function badge(pincode: string | null | undefined): string {
  const pin = whole(pincode)
  if (!pin) return anyBadge
  const size = sizeOf(pin), sun = luck(pin + 's')() > .5 ? 34 : -34
  return `<svg viewBox="-50 -84 100 100" aria-hidden="true"><rect x="-50" y="-84" width="100" height="100" fill="${SKY[landOf(pin)]}"/><circle cx="${sun}" cy="-66" r="8" fill="${G}"/>${
    line(1.7, back(pin, 100) + row(pin, size > 1 ? 92 : 84, size, false) + front(pin, 100) + p('M-50 0H50'))}</svg>`
}

/** The same town, wide: on its own page and above the customer's chat. */
export function skyline(pincode: string | null | undefined, width: number): string {
  const pin = whole(pincode)
  return pin ? line(1.5, back(pin, width) + row(pin, width - 10, sizeOf(pin), true) + front(pin, width) + p(`M${-width / 2 - 12} 0H${width / 2 + 12}`)) : anyWide(width)
}
/** Only its three or four buildings, to stand on the globe with open sky around them. */
export const onGlobe = (pincode: string) => {
  const pin = whole(pincode)
  return pin ? line(1.3, row(pin, sizeOf(pin) > 1 ? 92 : 84, sizeOf(pin), false)) : line(1.5, pinMark(1.2))
}
export const skyOf = (pincode: string | null | undefined): string => {
  const pin = whole(pincode), land = pin ? landOf(pin) : 'plain'
  return `linear-gradient(#fff, ${SKY[land]} 60%, ${land === 'desert' ? '#ffe9ad' : '#c9dcff'})`
}

const STATES: [string, string][] = [['11', 'Delhi'], ['12 13', 'Haryana'], ['14 15', 'Punjab'], ['16', 'Chandigarh'], ['17', 'Himachal Pradesh'], ['18', 'Jammu'], ['19', 'Kashmir and Ladakh'],
  ['20 21 22 23 25 27 28', 'Uttar Pradesh'], ['24 26', 'Uttarakhand'], ['30 31 32 33 34', 'Rajasthan'], ['36 37 38 39', 'Gujarat'], ['40 41 42 43 44', 'Maharashtra'], ['45 46 47 48', 'Madhya Pradesh'],
  ['49', 'Chhattisgarh'], ['50', 'Telangana'], ['51 52 53', 'Andhra Pradesh'], ['56 57 58 59', 'Karnataka'], ['60 61 62 63 64', 'Tamil Nadu'], ['67 68 69', 'Kerala'], ['70 71 72 73 74', 'West Bengal'],
  ['75 76 77', 'Odisha'], ['78', 'Assam'], ['79', 'the Northeast'], ['80 81 82 84 85', 'Bihar'], ['83', 'Jharkhand']]
const NEAR: Record<string, string> = { 403: 'Goa', 605: 'Puducherry', 737: 'Sikkim', 791: 'Arunachal Pradesh', 793: 'Meghalaya', 795: 'Manipur', 796: 'Mizoram', 797: 'Nagaland', 799: 'Tripura', 814: 'Jharkhand', 826: 'Jharkhand' }
for (const pin of ['242', '243', '244', '245', '247']) NEAR[pin] = 'Uttar Pradesh'
export const stateOf = (pincode: string | null | undefined): string => !pincode || !planned(pincode) ? '' : NEAR[pincode.slice(0, 3)] ?? STATES.find(([pins]) => pins.includes(pincode.slice(0, 2)))?.[1] ?? ''
