import { useEffect, useRef, useState } from 'react'
import { R, SLOT, STOPS, ground, mark, rim, standing, van } from './art'

const PICTURE = ground('turning') + STOPS.map(s => standing(s, 0, true)).join('') + rim + `<g transform="translate(720 1)" class="driving">${van}</g>
  <defs><linearGradient id="night" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#061653" stop-opacity="0"/><stop offset="1" stop-color="#061653"/></linearGradient></defs>
  <rect y="190" width="1440" height="272" fill="url(#night)"/>`
const SPEED = 2.3  // degrees a second

/** India's landmarks on a turning globe. The van stays on top; each city it passes gets its parcel booked. Drag to spin. */
export function Globe({ booked }: { booked: string }) {
  const box = useRef<HTMLDivElement>(null)
  const [near, setNear] = useState({ stop: 0, done: false })

  useEffect(() => {
    const cities = [...box.current!.querySelectorAll('.stop')], done: boolean[] = []
    let turned = -4, push = 0, held: number | null = null, before = performance.now(), frame = 0, shown = ''

    function place() {
      let nearest = -1, distance = 99
      cities.forEach((city, i) => {
        // How far this city is from the top, between -36 and 36 degrees.
        const angle = ((i * SLOT - turned + 36) % 72 + 72) % 72 - 36
        city.setAttribute('transform', `rotate(${angle.toFixed(3)} 720 ${R})`)
        const passed = angle < .4
        if (done[i] !== passed) { done[i] = passed; city.querySelector('.mark')!.innerHTML = mark(passed) }
        if (angle > -SLOT * .38 && angle < SLOT * .62 && Math.abs(angle) < distance) { nearest = i; distance = Math.abs(angle) }
      })
      const key = `${nearest} ${done[nearest]}`
      if (nearest >= 0 && key !== shown) { shown = key; setNear({ stop: nearest, done: done[nearest] }) }
    }
    function step(now: number) {
      const seconds = Math.min(50, now - before) / 1000
      before = now
      if (held === null) { turned += (SPEED + push) * seconds; push *= .12 ** seconds; place() }
      frame = requestAnimationFrame(step)
    }
    const el = box.current!
    const degrees = (pixels: number) => pixels * 1440 / el.querySelector('svg')!.getBoundingClientRect().width / R * 57.3
    el.onpointerdown = e => { held = e.clientX; push = 0; el.setPointerCapture(e.pointerId) }
    el.onpointermove = e => {
      if (held === null) return
      const moved = degrees(held - e.clientX)
      turned += moved; push = Math.max(-60, Math.min(60, moved * 40)); held = e.clientX
      place()
    }
    el.onpointerup = el.onpointercancel = () => { held = null }
    place()
    if (!matchMedia('(prefers-reduced-motion: reduce)').matches) frame = requestAnimationFrame(step)
    return () => cancelAnimationFrame(frame)
  }, [])

  return (
    <div className="globe" ref={box}>
      <svg viewBox="0 -300 1440 760" role="img" aria-label="A delivery van drives over a turning globe with seven Indian landmarks. Each failed parcel it passes is booked again."
        dangerouslySetInnerHTML={{ __html: PICTURE }} />
      <div className="passing" aria-hidden="true"><q>{STOPS[near.stop].says}</q>{near.done && <b><i>✓</i> Booked: {booked}, morning</b>}</div>
    </div>
  )
}
