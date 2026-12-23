import { type CSSProperties, type FormEvent, useEffect, useRef, useState } from 'react'
import { R, SLOT, STOPS, type Stop, ground, mark, rim, standing, van } from './art'
import { onGlobe, stateOf } from './town'
import { stillness, truck } from './truck'

const PICTURE = ground('turning') + STOPS.map(s => standing(s, 0, true)).join('') + rim + `<g transform="translate(720 1)" class="driving">${van}</g>
  <defs><linearGradient id="night" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#061653" stop-opacity="0"/><stop offset="1" stop-color="#061653"/></linearGradient></defs>
  <rect y="190" width="1440" height="272" fill="url(#night)"/>`
const SPEED = 1.2  // degrees a second, by itself
const PER_PIXEL = .03  // degrees for each pixel scrolled
const TOUR = 1800  // pixels of scroll for the full circle
const ROAD = 28  // how far the wheels roll for each degree

const HINDI = ['Delhi', 'Haryana', 'Himachal Pradesh', 'Uttar Pradesh', 'Uttarakhand', 'Rajasthan', 'Madhya Pradesh', 'Chhattisgarh', 'Bihar', 'Jharkhand']
/** Any pincode in India as a stop on the globe. */
const anyStop = (pincode: string): Stop => {
  const state = stateOf(pincode)
  return { city: `${pincode.slice(0, 3)} ${pincode.slice(3)}${state ? `, ${state}` : ''}`, pincode,
    ...state === 'Tamil Nadu' ? { says: 'நாளை காலை வாருங்கள்', lang: 'ta' } : HINDI.includes(state) ? { says: 'कल सुबह भेज दीजिए', lang: 'hi' } : { says: 'tomorrow morning, please', lang: 'en' } }
}

/** Indian towns on a turning globe, each drawn from its pincode. The van stays on top; each town it passes gets its parcel booked. Scroll to drive, drag to spin.
 * After a tap on the button the page holds here, and the scroll drives the van once around all seven cities. */
export function Globe({ booked }: { booked: string }) {
  const box = useRef<HTMLDivElement>(null)
  const [near, setNear] = useState({ stop: 0, done: false })
  const [visited, setVisited] = useState<number | null>(null)  // cities booked on the tour; null when there is no tour
  const tourist = useRef({ start: () => {}, skip: () => {}, visit: (_: Stop) => {} })
  const [stops, setStops] = useState(STOPS)
  const [pincode, setPincode] = useState('')

  useEffect(() => {
    const cities = [...box.current!.querySelectorAll('.stop')], done: boolean[] = []
    const el = box.current!, driver = truck(el.querySelector('.van')!), still = stillness()
    let target: number | null = null, rest = 0  // where the van is sent by a typed pincode, and how long it waits there
    let turned = -4, scrolled = scrollY, push = 0, held: number | null = null, before = performance.now(), frame = 0, shown = ''

    // The tour: where it began, how far each city was from the van, and how much of the circle is done.
    let tour: { base: number; from: number; left: number[]; part: number; begun: boolean } | null = null, resting = 0
    const opening = el.parentElement!, drive = opening.parentElement!
    const angleOf = (i: number) => ((i * SLOT - turned + 36) % 72 + 72) % 72 - 36  // from the top, between -36 and 36 degrees
    const hold = () => opening.style.setProperty('--hold', `${-el.offsetTop}px`)
    const jump = (top: number) => scrollTo({ top, behavior: 'instant' })

    function place() {
      let nearest = -1, distance = 99
      cities.forEach((city, i) => {
        const angle = angleOf(i)
        city.setAttribute('transform', `rotate(${angle.toFixed(3)} 720 ${R})`)
        const passed = tour ? 72 * tour.part >= tour.left[i] : angle < .4
        if (done[i] !== passed) { done[i] = passed; city.querySelector('.mark')!.innerHTML = mark(passed) }
        if (angle > -SLOT * .38 && angle < SLOT * .62 && Math.abs(angle) < distance) { nearest = i; distance = Math.abs(angle) }
      })
      const key = `${nearest} ${done[nearest]}`
      if (nearest >= 0 && key !== shown) { shown = key; setNear({ stop: nearest, done: done[nearest] }) }
    }
    function step(now: number) {
      const seconds = Math.min(50, now - before) / 1000
      before = now
      if (held === null && !tour && el.getBoundingClientRect().bottom > 0) {
        const left = target === null ? 0 : target - turned
        if (target !== null && left < .05 && (rest -= seconds) <= 0) target = null
        const moved = target === null ? (SPEED + push) * seconds : Math.min(left, Math.max(2, left * 1.8) * seconds)
        turned += moved; push *= .12 ** seconds
        driver.roll(moved * ROAD); place()
      }
      frame = requestAnimationFrame(step)
    }
    function scroll() {
      const moved = scrollY - scrolled
      scrolled = scrollY
      driver.push(moved)
      if (!tour) { turned += moved * PER_PIXEL; return }
      tour.part = Math.max(0, Math.min(1, (scrollY - tour.from) / TOUR))
      tour.begun ||= tour.part > 0
      turned = tour.base + 72 * tour.part
      place()
      setVisited(tour.left.filter(degrees => 72 * tour!.part >= degrees).length)
      clearTimeout(resting)
      resting = setTimeout(leave, 220)
    }
    function start() {
      hold()
      tour = { base: turned, from: drive.getBoundingClientRect().top + scrollY + el.offsetTop, left: cities.map((_, i) => (angleOf(i) - .4 + 72) % 72), part: 0, begun: false }
      drive.style.setProperty('--room', `${TOUR}px`)
      place()
      setVisited(0)
      scrollTo({ top: tour.from, behavior: 'smooth' })
    }
    function end(top?: number) {
      tour = null
      drive.style.removeProperty('--room')
      if (top !== undefined) jump(top)
      scrolled = scrollY
      setVisited(null)
    }
    /** Once they have scrolled past, take the extra room away without moving what they see. */
    function leave() {
      if (!tour) return
      if (scrollY > tour.from + TOUR + 300) end(scrollY - TOUR)
      else if (tour.begun && scrollY < tour.from - 200) end()
    }
    /** Builds the asked town just beyond the horizon and drives there. */
    function visit(stop: Stop) {
      if (tour) return
      const i = cities.map((_, n) => n).filter(n => angleOf(n) > SLOT).sort((a, b) => angleOf(a) - angleOf(b)).at(-1)!
      cities[i].querySelector('.built')!.innerHTML = onGlobe(stop.pincode)
      cities[i].querySelector('text')!.textContent = stop.city
      setStops(now => now.map((s, n) => n === i ? stop : s))
      target = turned + angleOf(i); rest = 6; push = 0
      if (still) { turned = target; target = null; place() }
    }
    tourist.current = { visit, start, skip: () => { if (tour) end(tour.from) } }
    const degrees = (pixels: number) => pixels * 1440 / el.querySelector('svg')!.getBoundingClientRect().width / R * 57.3
    el.onpointerdown = e => { if (tour || (e.target as Element).closest('.tour')) return; target = null; held = e.clientX; push = 0; el.setPointerCapture(e.pointerId) }
    el.onpointermove = e => {
      if (held === null) return
      const moved = degrees(held - e.clientX)
      turned += moved; push = Math.max(-60, Math.min(60, moved * 40)); held = e.clientX
      driver.roll(moved * ROAD); place()
    }
    el.onpointerup = el.onpointercancel = () => { held = null }
    place()
    hold()
    addEventListener('resize', hold)
    if (!still) { frame = requestAnimationFrame(step); addEventListener('scroll', scroll, { passive: true }) }
    return () => { cancelAnimationFrame(frame); clearTimeout(resting); removeEventListener('scroll', scroll); removeEventListener('resize', hold); driver.stop() }
  }, [])

  function go(e: FormEvent) {
    e.preventDefault()
    if (/^[1-9]\d{5}$/.test(pincode)) tourist.current.visit(anyStop(pincode))
  }
  return (
    <div className="globe" id="globe" ref={box}>
      <svg viewBox="0 -300 1440 760" role="img" aria-label="A delivery van drives over a turning globe with Indian towns. Each failed parcel it passes is booked again."
        dangerouslySetInnerHTML={{ __html: PICTURE }} />
      <div className="passing" aria-hidden="true"><q lang={stops[near.stop].lang}>{stops[near.stop].says}</q>{near.done && <b><i>✓</i> Booked: {booked}, morning</b>}</div>
      <div className="tour">
        {visited === null ? <>
          <form onSubmit={go}><label htmlFor="pincode">Your pincode</label><input id="pincode" inputMode="numeric" autoComplete="postal-code" pattern="[1-9][0-9]{5}" maxLength={6} placeholder="821115" required value={pincode} onChange={e => setPincode(e.target.value.replace(/\D/g, ''))} /><button className="main">Drive there</button></form>
          <button className="across" onClick={() => tourist.current.start()}>▶ Drive across India</button></> : <>
          <p role="status" style={{ '--part': visited / STOPS.length } as CSSProperties}><b>{visited === STOPS.length ? `All ${visited} cities booked` : `${visited} of ${STOPS.length} cities booked`}</b><span>{visited === STOPS.length ? 'Keep scrolling' : 'Scroll to drive'}</span></p>
          <button onClick={() => tourist.current.skip()}>Skip</button></>}
      </div>
    </div>
  )
}
