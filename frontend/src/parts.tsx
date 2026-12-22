import { LETTERS } from './logo'
import { useEffect, useRef, useState } from 'react'
import { STOPS, SLOT, floor, ground, landmark, rim, standing } from './art'
import { call, why } from './api'

const LINES = {
  language: 'M4 5h16v11H11l-5 4v-4H4zM8.5 9h7M8.5 12.5h4', once: 'M4 8l8-4 8 4v8l-8 4-8-4zM9 12l2.2 2.2L15.5 10',
  stop: 'M12 3.5a8.5 8.5 0 1 0 0 17 8.5 8.5 0 0 0 0-17zM8.5 12h7', person: 'M12 4.8a3.7 3.7 0 1 0 0 7.4 3.7 3.7 0 0 0 0-7.4zM5 20c.6-4.3 3.5-6 7-6s6.4 1.7 7 6',
  clock: 'M12 3.5a8.5 8.5 0 1 0 0 17 8.5 8.5 0 0 0 0-17zM12 7.5V12l3 2', money: 'M7 5h10M7 9h10M7 5c8 0 8 8 0 8l7 6', send: 'M4 12 20 5l-5 15-3.5-6z',
  edit: 'M5 6h14v13H5zM5 10h14M9 4v4M15 4v4', bell: 'M6 16V11a6 6 0 0 1 12 0v5l1.5 2h-15zM10 20.5h4', pin: 'M12 21c-4.8-5.3-6.7-8-6.7-11.2a6.7 6.7 0 0 1 13.4 0c0 3.2-1.9 5.9-6.7 11.2zM12 7.5a2.3 2.3 0 1 0 0 4.6 2.3 2.3 0 0 0 0-4.6z', phone: 'M6 3.5h3.5l1.5 4.5-2.2 1.6a12 12 0 0 0 5.6 5.6l1.6-2.2 4.5 1.5V18a2.5 2.5 0 0 1-2.7 2.5A16 16 0 0 1 3.5 6.2 2.5 2.5 0 0 1 6 3.5z', running: 'M4 12a8 8 0 1 0 3-6.2M4 4v4h4',
}
export type IconName = keyof typeof LINES
export const Icon = ({ name }: { name: IconName }) => <svg className="icon" viewBox="0 0 24 24" aria-hidden="true"><path d={LINES[name]} /></svg>

export const Logo = () => (
  <svg className="logo" viewBox="4 -74 505 76" role="img" aria-label="NDR Rescue">
    <path d={LETTERS} />
    <path className="turn" d="M399-50.1v27.7a18.65 18.65 0 0 0 37.3 0V-47" />
    <path className="arrow" d="M425.1-47h22.4L436.3-65z" />
  </svg>
)

/** The first letters of a town, as on a milestone. Indian scripts are cut between whole letters. */
function letters(town: string): string {
  const name = town.replace(/[^\p{L}\p{M}]/gu, '')
  return /^[a-z]/i.test(name) ? name.slice(0, 3).toUpperCase() : [...new Intl.Segmenter().segment(name)].slice(0, 2).map(part => part.segment).join('')
}

/** A famous city shows its landmark. Any other town in India gets a highway milestone with its own letters. */
export function City({ name, waiting }: { name: string; waiting?: boolean }) {
  const kind = `city ${waiting ? 'waiting' : ''}`, drawing = landmark(name)
  if (drawing) return <i className={kind} dangerouslySetInnerHTML={{ __html: drawing }} />
  return (
    <i className={kind}>
      <svg className="milestone" viewBox="4 2 52 56" aria-hidden="true">
        <path className="stone" d="M10 54V25a20 20 0 0 1 40 0v29z" /><path className="top" d="M10 27v-2a20 20 0 0 1 40 0v2z" />
        <path d="M10 54V25a20 20 0 0 1 40 0v29M10 27h40M6 54h48" />
        {name.trim() ? <text x="30" y="46">{letters(name)}</text> : <path className="pin" d="M30 50c-5-5.5-7-8.5-7-11.5a7 7 0 0 1 14 0c0 3-2 6-7 11.5z" />}
      </svg>
    </i>
  )
}
export const cityName = (city: string) => city.trim().replace(/(^|\s)[a-z]/g, letter => letter.toUpperCase()) || 'City not given'

export function Header() {
  const here = location.pathname
  const link = (to: string, label: string) => <a href={to} aria-current={here.startsWith(to) ? 'page' : undefined}>{label}</a>
  return (
    <header className="nav wrap">
      <a className="brand" href="/"><Logo /></a>
      <nav>{link('/console', 'Orders')}{link('/results', 'Results')}{link('/proof', 'Tests')}</nav>
      {here === '/' && <a className="button main" href="#try">Try the chat</a>}
    </header>
  )
}

// The working pages rest on a still picture of the same globe.
const STILL = ground('still') + [4, 5, 6, 0, 1, 2, 3].map((n, place) => standing(STOPS[n], (place - 3) * SLOT)).join('') + rim
export const Scene = () => <div className="scene" aria-hidden="true"><svg viewBox="0 -300 1440 560" dangerouslySetInnerHTML={{ __html: STILL }} /></div>

export const Tick = () => <svg className="tick" viewBox="0 0 20 20" aria-hidden="true"><path d="m5 10.5 3.5 3.5L15 6.5" /></svg>

interface Side { booked_once: number; booked_twice: number; not_booked: number }
interface LabResult { ours: Side; simple: Side }

/** The reliability test: 100 customers, a courier system that fails, a simple program and ours. Runs on the server. */
export function Lab() {
  const [rate, setRate] = useState(30)
  const [result, setResult] = useState<LabResult | null>(null)
  const [error, setError] = useState('')
  const known = useRef<Record<number, LabResult>>({})
  useEffect(() => {
    if (known.current[rate]) return setResult(known.current[rate])
    let current = true
    const wait = setTimeout(() => {
      call<LabResult>('/lab', { failure_rate: rate / 100 }).then(r => {
        known.current[rate] = r
        if (current) { setResult(r); setError('') }
      }, e => current && setError(why(e)))
    }, 120)
    return () => { current = false; clearTimeout(wait) }
  }, [rate])
  const side = (name: string, s?: Side) => (
    <figure>
      <svg viewBox="-158 -96 316 192" role="img" aria-label={s ? `${s.booked_twice} of 100 sent twice, ${s.not_booked} not booked` : 'Running the test'}
        dangerouslySetInnerHTML={{ __html: floor(s?.booked_twice ?? 0, s?.not_booked ?? 0) }} />
      <figcaption><strong>{s ? `${s.booked_twice} sent twice` : '…'}</strong>{name}</figcaption>
    </figure>
  )
  return (
    <div className="lab">
      <label>If the courier system fails {rate}% of the time
        <input type="range" min={0} max={60} step={10} value={rate} onChange={e => setRate(Number(e.target.value))} /></label>
      {error && <p className="error" role="alert">{error}</p>}
      <div className="sides">{side('Simple software', result?.simple)}{side('NDR Rescue', result?.ours)}</div>
      <p className="small">Each blue box is a customer. An orange box on top is a second van sent by mistake. This test runs now, with 100 customers, on our own copy of the courier system.</p>
    </div>
  )
}
