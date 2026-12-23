// The globe, the van and the test floor, made from a few simple shapes. The towns are in town.ts. Nothing is downloaded.
import { onGlobe } from './town'

const wheel = (x: number) => `<g transform="translate(${x} -7)"><g class="wheel"><circle r="7.5" fill="#1a1d2e"/><path d="M0-5V5M-5 0H5" stroke="#fff" stroke-width="1.5"/><circle r="2.2" fill="#ffc93c" stroke="none"/></g></g>`
export const van = `<g class="van"><path class="wind" d="M-54 -34h-16M-56 -24h-26M-54 -14h-14"/><path d="M-46 -8V-40h52v32zM6 -8V-33h17l14 14v11z" fill="#fff"/><path d="M12 -20v-8h9l8 8z" fill="#cfe0f5"/><path d="M-46 -22H6" stroke="#f26a2e" stroke-width="5"/>${wheel(-28)}${wheel(20)}</g>`

export interface Stop { city: string; pincode: string; says: string; lang: string }
/** The towns on the globe. Each customer writes as people there do, and our agent understood every one as "tomorrow morning". */
export const STOPS: Stop[] = [
  { city: 'Mumbai', pincode: '400001', says: 'kal subah bhej do na', lang: 'hi-Latn' },
  { city: 'Bikaner', pincode: '334001', says: 'कल सुबह भेज दीजिए', lang: 'hi' },
  { city: 'Shimla', pincode: '171001', says: 'kal subah bhej do', lang: 'hi-Latn' },
  { city: 'Sasaram', pincode: '821115', says: 'कल सुबह भिजवा दीजिए', lang: 'hi' },
  { city: 'Hyderabad', pincode: '500001', says: 'tomorrow morning bhej do', lang: 'hi-Latn' },
  { city: 'Madurai', pincode: '625001', says: 'நாளை காலை வாருங்கள்', lang: 'ta' },
  { city: 'Kolkata', pincode: '700001', says: 'kal subah pathao please', lang: 'hi-Latn' },
]

// --- the globe: a circle of radius R whose top sits at (720, 0) ---
export const R = 1600, SLOT = 72 / STOPS.length  // seven cities share a repeating arc of 72 degrees
export const ground = (id: string) => `<defs>
  <radialGradient id="earth-${id}" gradientUnits="userSpaceOnUse" cx="720" cy="${R}" r="${R}"><stop offset=".7" stop-color="#061653"/><stop offset=".86" stop-color="#0a2378"/><stop offset=".94" stop-color="#123fb8"/><stop offset=".985" stop-color="#2f69ec"/><stop offset="1" stop-color="#8fb9ff"/></radialGradient>
  <radialGradient id="glow-${id}" gradientUnits="userSpaceOnUse" cx="720" cy="${R}" r="${R + 330}"><stop offset="${R / (R + 330)}" stop-color="#5c94ff" stop-opacity=".95"/><stop offset="${(R + 90) / (R + 330)}" stop-color="#8fb9ff" stop-opacity=".6"/><stop offset="1" stop-color="#dbe9ff" stop-opacity="0"/></radialGradient></defs>
  <circle cx="720" cy="${R}" r="${R + 330}" fill="url(#glow-${id})"/><circle cx="720" cy="${R}" r="${R}" fill="url(#earth-${id})"/>`
export const rim = `<circle class="rim" cx="720" cy="${R}" r="${R}"/>`
export const standing = (s: Stop, turned = 0, named = false) => `<g class="stop" transform="rotate(${turned} 720 ${R})"><g transform="translate(720 0)">
  <g class="built" transform="scale(1.62)">${onGlobe(s.pincode)}</g>${named ? `<g class="mark"></g><text y="78" text-anchor="middle">${s.city}</text>` : ''}</g></g>`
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
