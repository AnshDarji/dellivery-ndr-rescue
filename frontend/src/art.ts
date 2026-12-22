// Every drawing on the site, made from a few simple shapes. All of it is our own; nothing is downloaded.
// Landmarks stand on y = 0 and are drawn upwards. Their three tones come from the stylesheet.
const A = 'var(--ma)', B = 'var(--mb)', D = 'var(--md)'
const rect = (x: number, y: number, w: number, h: number, f = A) => `<rect x="${x}" y="${-y - h}" width="${w}" height="${h}" fill="${f}"/>`
const arch = (cx: number, y: number, w: number, h: number, f = D) => { const l = cx - w / 2, r = cx + w / 2, s = -(y + h - w * .62); return `<path d="M${l} ${-y}V${s}Q${l} ${s - w * .42} ${cx} ${-y - h}Q${r} ${s - w * .42} ${r} ${s}V${-y}Z" fill="${f}"/>` }
const round = (cx: number, y: number, w: number, h: number, f = D) => `<path d="M${cx - w / 2} ${-y}V${-(y + h - w / 2)}A${w / 2} ${w / 2} 0 0 1 ${cx + w / 2} ${-(y + h - w / 2)}V${-y}Z" fill="${f}"/>`
const dome = (cx: number, y: number, w: number, h: number, f = A) => `<path d="M${cx - w * .4} ${-y}C${cx - w * .66} ${-y - h * .38} ${cx - w * .42} ${-y - h * .7} ${cx} ${-y - h}C${cx + w * .42} ${-y - h * .7} ${cx + w * .66} ${-y - h * .38} ${cx + w * .4} ${-y}Z" fill="${f}"/><path d="M${cx} ${-y - h}v${-Math.max(5, h * .2)}"/>`
const poly = (p: number[][], f = A) => `<polygon points="${p.map(([x, y]) => `${x},${-y}`).join(' ')}" fill="${f}"/>`
const line = (x1: number, y1: number, x2: number, y2: number) => `<path d="M${x1} ${-y1}L${x2} ${-y2}"/>`

const tajMinaret = (x: number) => poly([[x - 6, 14], [x + 6, 14], [x + 4, 128], [x - 4, 128]]) + rect(x - 7, 52, 14, 3) + rect(x - 7, 90, 14, 3) + rect(x - 7, 126, 14, 4) + rect(x - 4, 130, 8, 8, B) + dome(x, 138, 11, 11)
const taj = () => rect(-160, 0, 320, 14, B) + [-146, -92, 92, 146].map(tajMinaret).join('') + rect(-62, 14, 124, 74) + poly([[-62, 14], [-76, 14], [-76, 88], [-62, 88]], B) + poly([[62, 14], [76, 14], [76, 88], [62, 88]], B) +
  [-47, 47].map(x => rect(x - 13, 14, 26, 74, A) + arch(x, 18, 15, 28) + arch(x, 53, 15, 28)).join('') + [-69, 69].map(x => arch(x, 18, 8, 26) + arch(x, 53, 8, 26)).join('') + rect(-26, 14, 52, 86) + arch(0, 14, 35, 72) +
  [-46, 46].map(x => rect(x - 11, 88, 22, 13, B) + dome(x, 101, 25, 22)).join('') + rect(-27, 100, 54, 18, B) + dome(0, 118, 74, 66)

const indiaGate = () => rect(-62, 0, 124, 8, B) + rect(-56, 8, 112, 104) + arch(0, 8, 46, 88) + [-42, 42].map(x => round(x, 8, 13, 30) + rect(x - 8, 62, 16, 22, B)).join('') + rect(-61, 112, 122, 7, B) + rect(-50, 119, 100, 16) + rect(-54, 135, 108, 5, B) + rect(-30, 140, 60, 8) + `<path d="M-15 -148a15 9 0 0 1 30 0z" fill="${B}"/>`

const qutub = () => { const w = [21, 17, 14, 11, 9, 7], h = [0, 72, 122, 162, 192, 214]; let o = rect(-26, 0, 52, 6, B); for (let i = 0; i < 5; i++) { const a = h[i] + 6, b = h[i + 1] + 6; o += poly([[-w[i], a], [w[i], a], [w[i + 1], b], [-w[i + 1], b]], i > 2 ? B : A) + [-.5, 0, .5].map(k => line(w[i] * k, a, w[i + 1] * k, b)).join('') + rect(-w[i + 1] - 4, b - 3, w[i + 1] * 2 + 8, 5, D) } return o + arch(0, 6, 10, 20) + dome(0, 222, 10, 8) }

const hawaMahal = () => { const rows = [[84, 34, 0], [84, 30, 34], [70, 27, 64], [50, 25, 91], [28, 23, 116]]; let o = ''
  rows.forEach(([w, h, y], r) => { o += rect(-w, y, w * 2, h, r % 2 ? B : A); const n = [7, 7, 6, 4, 2][r], s = w * 2 / n; for (let i = 0; i < n; i++) { const x = -w + s * (i + .5); o += r ? arch(x, y + 5, s * .56, h - 10) : (i === 3 ? arch(x, 0, 18, 27) : arch(x, 8, s * .5, 20)) } })
  return o + [[-77, 64], [77, 64], [-60, 91], [60, 91], [-39, 116], [39, 116]].map(([x, y]) => dome(x, y, 13, 11)).join('') + [-14, 14].map(x => dome(x, 139, 24, 18)).join('') }

const gateway = () => { const tower = (x: number) => rect(x - 9, 0, 18, 112) + rect(x - 11, 74, 22, 4, D) + rect(x - 11, 110, 22, 4, D) + rect(x - 7, 114, 14, 12, B) + dome(x, 126, 17, 14)
  return `<path d="M-30 -104a30 20 0 0 1 60 0z" fill="${B}"/>` + rect(-92, 0, 184, 78) + rect(-95, 78, 190, 5, D) + [-62, 62].map(x => arch(x, 0, 28, 52) + rect(x - 12, 60, 24, 10, B)).join('') + rect(-34, 0, 68, 104) + arch(0, 0, 40, 78) + rect(-20, 86, 40, 11, B) + [-88, -37, 37, 88].map(tower).join('') }

const charminar = () => { const m = (x: number, w: number) => rect(x - w, 0, w * 2, 138) + [58, 92, 126].map(y => rect(x - w - 3, y, w * 2 + 6, 5, D)).join('') + rect(x - w + 2, 138, w * 2 - 4, 20, B) + rect(x - w - 1, 158, w * 2 + 2, 4, D) + dome(x, 162, w * 2.5, 20)
  return rect(-48, 0, 96, 92) + arch(0, 0, 54, 60) + rect(-48, 64, 96, 4, D) + [-32, -16, 0, 16, 32].map(x => arch(x, 71, 10, 17)).join('') + rect(-44, 92, 88, 22, B) + [-30, -15, 0, 15, 30].map(x => arch(x, 95, 8, 14)).join('') + [-56, 56].map(x => m(x, 10)).join('') }

const gopuram = () => { let o = rect(-62, 0, 124, 34) + rect(-66, 34, 132, 5, D) + round(0, 0, 24, 30), y = 39, w = 56
  for (let i = 0; i < 7; i++) { const h = 20 - i, n = w * .87; o += poly([[-w, y], [w, y], [n, y + h], [-n, y + h]], i % 2 ? B : A) + rect(-n - 3, y + h - 3, n * 2 + 6, 4, D); const k = 7 - Math.floor(i / 2) * 2; for (let j = 0; j < k; j++) o += round((j - (k - 1) / 2) * (n * 1.75 / k), y + 2, j === (k - 1) / 2 ? 9 : 6, h - 7); y += h; w = n - 1 }
  o += `<path d="M${-w - 3} ${-y}C${-w - 7} ${-y - 26} ${w + 7} ${-y - 26} ${w + 3} ${-y}Z" fill="${B}"/>`; for (const x of [-12, -4, 4, 12]) o += line(x, y + 18, x, y + 28); return o }

const howrah = () => { const T = 74, E = 168, top = (x: number) => { const a = Math.abs(x); return a <= T ? 62 + 46 * (a / T) ** 2 : 108 - 78 * ((a - T) / (E - T)) }; const p: number[] = []; let o = ''
  for (let x = -E; x <= E; x += 12) p.push(x); if (!p.includes(E)) p.push(E)
  o += `<path d="${p.map((x, i) => `${i ? 'L' : 'M'}${x} ${-top(x)}`).join('')}" fill="none"/>`
  for (let x = -156, i = 0; x <= 156; x += 24, i++) o += line(x, 30, x, top(x)) + (x < 156 ? (x < 0 ? line(x, 30, x + 24, top(x + 24)) : line(x, top(x), x + 24, 30)) : '')
  return o + rect(-176, 22, 352, 8, D) + [-T, T].map(x => rect(x - 5, 0, 10, 110, A) + rect(x - 11, 0, 22, 14, B)).join('') }

const wheel = (x: number) => `<g transform="translate(${x} -7)"><g class="wheel"><circle r="7.5" fill="#1a1d2e"/><path d="M0-5V5M-5 0H5" stroke="#fff" stroke-width="1.5"/><circle r="2.2" fill="#ffc93c" stroke="none"/></g></g>`
export const van = `<g class="van"><path class="wind" d="M-54 -34h-16M-56 -24h-26M-54 -14h-14"/><path d="M-46 -8V-40h52v32zM6 -8V-33h17l14 14v11z" fill="#fff"/><path d="M12 -20v-8h9l8 8z" fill="#cfe0f5"/><path d="M-46 -22H6" stroke="#f26a2e" stroke-width="5"/>${wheel(-28)}${wheel(20)}</g>`

const delhi = () => `<g transform="translate(-66 0)">${qutub()}</g><g transform="translate(30 0)">${indiaGate()}</g>`
export interface Stop { city: string; draw: () => string; tone: number; size: number; says: string; lang: string }
/** The cities on the globe. Each customer writes as people there do, and our agent understood every one as "tomorrow morning". */
export const STOPS: Stop[] = [
  { city: 'Mumbai', draw: gateway, tone: 1, size: .98, says: 'kal subah bhej do na', lang: 'hi-Latn' },
  { city: 'Jaipur', draw: hawaMahal, tone: 2, size: .98, says: 'कल सुबह भेज दीजिए', lang: 'hi' },
  { city: 'Delhi', draw: delhi, tone: 5, size: .95, says: 'kal subah bhej do', lang: 'hi-Latn' },
  { city: 'Agra', draw: taj, tone: 4, size: .8, says: 'कल सुबह भिजवा दीजिए', lang: 'hi' },
  { city: 'Hyderabad', draw: charminar, tone: 1, size: .98, says: 'tomorrow morning bhej do', lang: 'hi-Latn' },
  { city: 'Madurai', draw: gopuram, tone: 2, size: .98, says: 'நாளை காலை வாருங்கள்', lang: 'ta' },
  { city: 'Kolkata', draw: howrah, tone: 3, size: .64, says: 'kal subah pathao please', lang: 'hi-Latn' },
]

// The same landmarks cropped to a small square: drawing, x, y, width, height.
const PICTURES: Record<string, [() => string, number, number, number, number]> = {
  mumbai: [gateway, -102, -152, 204, 156], jaipur: [hawaMahal, -92, -172, 184, 176], delhi: [indiaGate, -72, -164, 144, 168],
  agra: [taj, -86, -208, 172, 212], hyderabad: [charminar, -78, -198, 156, 202], madurai: [gopuram, -72, -216, 144, 220], kolkata: [howrah, -182, -126, 364, 130],
}
const OTHER_NAMES: Record<string, string> = { 'new delhi': 'delhi', bombay: 'mumbai', calcutta: 'kolkata' }
/** The landmark of a famous city, or null: every other town gets a milestone (see City in parts.tsx). */
export function landmark(city: string): string | null {
  const name = city.trim().toLowerCase(), found = PICTURES[OTHER_NAMES[name] ?? name]
  if (!found) return null
  const [draw, x, y, w, h] = found
  return `<svg viewBox="${x} ${y} ${w} ${h}" aria-hidden="true"><g class="landmark" fill="none" stroke-linejoin="round" stroke-width="${Math.max(w, h) / 62}">${draw()}</g></svg>`
}

// --- the globe: a circle of radius R whose top sits at (720, 0) ---
export const R = 1600, SLOT = 72 / STOPS.length  // seven cities share a repeating arc of 72 degrees
export const ground = (id: string) => `<defs>
  <radialGradient id="earth-${id}" gradientUnits="userSpaceOnUse" cx="720" cy="${R}" r="${R}"><stop offset=".7" stop-color="#061653"/><stop offset=".86" stop-color="#0a2378"/><stop offset=".94" stop-color="#123fb8"/><stop offset=".985" stop-color="#2f69ec"/><stop offset="1" stop-color="#8fb9ff"/></radialGradient>
  <radialGradient id="glow-${id}" gradientUnits="userSpaceOnUse" cx="720" cy="${R}" r="${R + 330}"><stop offset="${R / (R + 330)}" stop-color="#5c94ff" stop-opacity=".95"/><stop offset="${(R + 90) / (R + 330)}" stop-color="#8fb9ff" stop-opacity=".6"/><stop offset="1" stop-color="#dbe9ff" stop-opacity="0"/></radialGradient></defs>
  <circle cx="720" cy="${R}" r="${R + 330}" fill="url(#glow-${id})"/><circle cx="720" cy="${R}" r="${R}" fill="url(#earth-${id})"/>`
export const rim = `<circle class="rim" cx="720" cy="${R}" r="${R}"/>`
export const standing = (s: Stop, turned = 0, named = false) => `<g class="stop" transform="rotate(${turned} 720 ${R})"><g transform="translate(720 0)">
  <g class="landmark" style="--tone:var(--tone-${s.tone})" fill="none" stroke-width="1.5" stroke-linejoin="round" stroke-linecap="round" transform="scale(${s.size})">${s.draw()}</g>${named ? `<g class="mark"></g><text y="76" text-anchor="middle">${s.city}</text>` : ''}</g></g>`
/** The parcel under a city: a cross until the van has passed, then a tick. */
export const mark = (booked: boolean) => `<g class="${booked ? 'booked' : 'failed'}"><rect x="-14" y="22" width="28" height="28" rx="7"/><path d="${booked ? 'm-6 36 4.5 5L7 30.5' : 'M-5 31 5 41M5 31-5 41'}"/></g>`

// --- 100 customers on a floor. A second box on top is a second courier sent by mistake ---
const at = (x: number, y: number, z: number) => `${((x - y) * .707).toFixed(1)},${((x + y - 200) * .3536 - z * .88).toFixed(1)}`
const face = (points: number[][], fill: string) => `<polygon points="${points.map(p => at(p[0], p[1], p[2])).join(' ')}" fill="${fill}"/>`
const block = (x: number, y: number, z: number, w: number, h: number, [top, left, right]: string[]) =>
  face([[x, y + w, z], [x + w, y + w, z], [x + w, y + w, z + h], [x, y + w, z + h]], left) + face([[x + w, y, z], [x + w, y + w, z], [x + w, y + w, z + h], [x + w, y, z + h]], right) +
  face([[x, y, z + h], [x + w, y, z + h], [x + w, y + w, z + h], [x, y + w, z + h]], top)
const BLUE = ['#b9d0ff', '#6f9bff', '#3b6cf0'], ORANGE = ['#ffb68d', '#ff7f49', '#e0561f'], STONE = ['#f4f8ff', '#c9d9f8', '#aec5f0']
// The numbers 0 to 99 in a mixed but fixed order, so the picture does not jump about.
let seed = 7
const MIXED = [...Array(100).keys()].map(i => [seed = seed * 16807 % 2147483647, i]).sort((a, b) => a[0] - b[0]).map(p => p[1])
export function floor(twice: number, missing: number): string {
  const second = new Set(MIXED.slice(0, twice)), none = new Set(missing ? MIXED.slice(-missing) : [])
  let o = block(-6, -6, -8, 212, 8, STONE)
  for (let i = 0; i < 100; i++) {
    const x = i % 10 * 20 + 3, y = Math.floor(i / 10) * 20 + 3
    if (!none.has(i)) o += block(x, y, 0, 14, 14, BLUE) + (second.has(i) ? block(x, y, 14, 14, 14, ORANGE) : '')
  }
  return `<g stroke="#1c2036" stroke-width=".8" stroke-linejoin="round">${o}</g>`
}
