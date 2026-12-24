import { useEffect, useRef, useState } from 'react'
import { van } from './art'
import { stillness, truck } from './truck'

/** The parts of the landing page, as stops on the road. */
const STOPS = [['how', 'How it works'], ['try', 'Try the chat'], ['test', 'The test'], ['end', 'Delivered']]
const START = 3, place = (stop: number) => 20 + stop * 24  // percent of the road
const TOP = 90  // a part counts as reached when it is this close to the top of the screen

/** Once the globe has scrolled away, the truck drives on here. It shows how far down the page you are. */
export function Road() {
  const road = useRef<HTMLElement>(null)
  const [shown, setShown] = useState(false)
  const [reached, setReached] = useState(-1)

  useEffect(() => {
    const el = road.current!, driver = truck(el.querySelector('.van')!), still = stillness()
    let before = scrollY
    function follow() {
      if (!still) driver.push(scrollY - before)
      before = scrollY
      const from = (id: string) => document.getElementById(id)!.getBoundingClientRect()
      const start = from('globe').bottom + scrollY - 170
      // At the bottom the truck has arrived, and the footer has a road of its own.
      setShown(scrollY > start && document.querySelector('footer')!.getBoundingClientRect().top > innerHeight * .75)
      // The last part may be too short to reach the top, so the end of the page counts too.
      const end = document.documentElement.scrollHeight - innerHeight - 2
      const at = [start, ...STOPS.map(([id]) => Math.min(end, from(id).top + scrollY - TOP))]
      const now = at.findLastIndex(y => scrollY >= y)
      const left = now < 1 ? START : place(now - 1), right = place(Math.max(now, 0))
      const part = now < 0 || now === STOPS.length ? 0 : (scrollY - at[now]) / Math.max(1, at[now + 1] - at[now])
      el.style.setProperty('--x', `${left + (right - left) * part}%`)
      setReached(now - 1)
    }
    follow()
    addEventListener('scroll', follow, { passive: true })
    addEventListener('resize', follow)
    return () => { removeEventListener('scroll', follow); removeEventListener('resize', follow); driver.stop() }
  }, [])

  return (
    <nav className={`road ${shown ? 'shown' : ''}`} aria-label="Parts of this page" ref={road}>
      <div>
        {STOPS.map(([id, name], i) => (
          <a key={id} href={`#${id}`} aria-label={name} style={{ left: `${place(i)}%` }} className={i <= reached ? 'reached' : ''} aria-current={i === reached ? 'location' : undefined}><i /><span>{name}</span></a>
        ))}
        <svg viewBox="-86 -46 128 48" aria-hidden="true" dangerouslySetInnerHTML={{ __html: van }} />
      </div>
    </nav>
  )
}
