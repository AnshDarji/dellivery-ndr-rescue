import { LETTERS } from './logo'
import { type CSSProperties, useEffect, useRef, useState } from 'react'
import { floor, ground, rim } from './art'
import { badge } from './town'
import { call, why } from './api'
import { Count } from './motion'
import { type Side, lab } from './summary'

const LINES = {
  language: 'M4 5h16v11H11l-5 4v-4H4zM8.5 9h7M8.5 12.5h4', once: 'M4 8l8-4 8 4v8l-8 4-8-4zM9 12l2.2 2.2L15.5 10',
  stop: 'M12 3.5a8.5 8.5 0 1 0 0 17 8.5 8.5 0 0 0 0-17zM8.5 12h7', person: 'M12 4.8a3.7 3.7 0 1 0 0 7.4 3.7 3.7 0 0 0 0-7.4zM5 20c.6-4.3 3.5-6 7-6s6.4 1.7 7 6',
  filter: 'M4 7h16M7 12h10M10 17h4', next: 'M10 7l5 5-5 5', previous: 'M14 7l-5 5 5 5', search: 'M11 5a6 6 0 1 0 0 12 6 6 0 0 0 0-12zM15.500 15.500 20 20', export: 'M12 4v11M8 11l4 4 4-4M5 19h14', close: 'M7 7l10 10M17 7 7 17', goes: 'M5 12h13.500M13 6.500l5.500 5.500-5.500 5.500', up: 'M12 19V5.500M6.500 11 12 5.500l5.500 5.500', play: 'M8 5.500v13L18.500 12z', pause: 'M8.500 6v12M15.500 6v12', back: 'M9 7 4.500 11.500 9 16M4.500 11.500H15a4.500 4.500 0 0 1 0 9h-3',
  clock: 'M12 3.5a8.5 8.5 0 1 0 0 17 8.5 8.5 0 0 0 0-17zM12 7.5V12l3 2', money: 'M7 5h10M7 9h10M7 5c8 0 8 8 0 8l7 6', send: 'M4 12 20 5l-5 15-3.5-6z',
  edit: 'M5 6h14v13H5zM5 10h14M9 4v4M15 4v4', bell: 'M6 16V11a6 6 0 0 1 12 0v5l1.5 2h-15zM10 20.5h4', pin: 'M12 21c-4.8-5.3-6.7-8-6.7-11.2a6.7 6.7 0 0 1 13.4 0c0 3.2-1.9 5.9-6.7 11.2zM12 7.5a2.3 2.3 0 1 0 0 4.6 2.3 2.3 0 0 0 0-4.6z', phone: 'M6 3.5h3.5l1.5 4.5-2.2 1.6a12 12 0 0 0 5.6 5.6l1.6-2.2 4.5 1.5V18a2.5 2.5 0 0 1-2.7 2.5A16 16 0 0 1 3.5 6.2 2.5 2.5 0 0 1 6 3.5z', running: 'M4 12a8 8 0 1 0 3-6.2M4 4v4h4',
}
export type IconName = keyof typeof LINES
export const Icon = ({ name }: { name: IconName }) => <svg className={`icon icon-${name}`} viewBox="0 0 24 24" aria-hidden="true"><path d={LINES[name]} /></svg>

export const Logo = () => (
  <svg className="logo" viewBox="4 -74 505 76" role="img" aria-label="NDR Rescue">
    <path d={LETTERS} />
    <path className="turn" d="M399-50.1v27.7a18.65 18.65 0 0 0 37.3 0V-47" />
    <path className="arrow" d="M425.1-47h22.4L436.3-65z" />
  </svg>
)

/** Every town in India has a picture of its own, drawn from its pincode. One we did not plan for gets the pin with a parcel. */
export const Town = ({ pincode, waiting }: { pincode: string | null | undefined; waiting?: boolean }) =>
  <i className={`town ${waiting ? 'waiting' : ''}`} dangerouslySetInnerHTML={{ __html: badge(pincode) }} />
export const cityName = (city: string) => city.trim().replace(/(^|\s)[a-z]/g, letter => letter.toUpperCase()) || 'City not given'

// The working pages rest on the same horizon, with nothing standing on it.
export const Scene = () => <div className="scene" aria-hidden="true"><svg viewBox="0 -420 1440 560" dangerouslySetInnerHTML={{ __html: ground('still') + rim }} /></div>

/** What the numbers say right now, under the title of the view. The words come from summary.ts. */
export const Summary = ({ children, page = false }: { children: string; page?: boolean }) => <p className={`summary ${page ? 'whole' : ''}`}>{page && <b>Summary</b>}<span>{children}</span></p>

export const Tick = () => <svg className="tick" viewBox="0 0 20 20" aria-hidden="true"><path d="m5 10.5 3.5 3.5L15 6.5" /></svg>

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
      <figcaption><strong>{s ? <Count>{`${s.booked_twice} sent twice`}</Count> : '…'}</strong>{name}</figcaption>
    </figure>
  )
  return (
    <div className="lab">
      <label>If the courier system fails {rate}% of the time
        <input type="range" min={0} max={60} step={10} value={rate} style={{ '--fill': `${rate / .6}%` } as CSSProperties} onChange={e => setRate(Number(e.target.value))} /></label>
      {error && <p className="error" role="alert">{error}</p>}
      <div className="sides">{side('Simple software', result?.simple)}{side('NDR Rescue', result?.ours)}</div>
      {result && <Summary>{lab(rate, result.simple, result.ours)}</Summary>}
      <p className="small">Each blue box is a customer. An orange box on top is a second van sent by mistake. This test runs now, with 100 customers, on our own copy of the courier system.</p>
    </div>
  )
}
