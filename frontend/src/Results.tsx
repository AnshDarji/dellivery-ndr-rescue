import { type CSSProperties, useEffect, useState } from 'react'
import { LANGUAGES, REASONS, callAndKeep, lastTime, rupees, why } from './api'
import { Count } from './motion'
import { Tick } from './parts'
import { SampleNote } from './Cities'
import { type Overview, sampleWeek } from './cities'

interface Group { name: string; chats: number; rescued: number }
interface Numbers {
  contacted: number; contacted_within_30_min: number; answered: number; resolved: number; rescued: number
  minutes_to_resolve_median: number | null; minutes_to_resolve_p90: number | null; double_bookings: number
  rupees_per_rescue: number | null; nobody_came: number; return_cost_avoided_at_most: number; groups: Record<string, number>
  by_reason: Group[]; by_language: Group[]; where: { desk: number; silent: number }; visits: Overview['visits']
  days: { date: string; contacted: number; fast: number; rescued: number; minutes: number | null }[]
}

const number = (n: number) => n.toLocaleString('en-IN')
const length = (m: number | null) => m === null ? 'none yet' : m < 1 ? '< 1 min' : m < 90 ? `${Math.round(m)} min` : `${(m / 60).toFixed(1)} h`

/** Of the customers who answered. From the two counts, so it is rounded only once. */
const share = (n: Numbers) => n.answered ? Math.round(100 * n.rescued / n.answered) : 0
const sample = new URLSearchParams(location.search).has('sample')

export function Results() {
  const [n, setN] = useState<Numbers | null>(sample ? null : lastTime('/metrics'))
  const [o, setO] = useState<Overview | null>(sample ? null : lastTime('/overview'))
  const [error, setError] = useState('')
  useEffect(() => {
    if (sample) return setO(sampleWeek())
    callAndKeep<Numbers>('/metrics').then(setN, e => setError(why(e)))
    callAndKeep<Overview>('/overview').then(setO, e => setError(why(e)))
  }, [])
  if (!o || !n && !sample) return <p className="empty">{error || 'Counting…'}</p>
  const booked = o.booked.came + o.booked.missed + o.booked.open, chats = Object.values(o.flow).flatMap(led => Object.values(led)).reduce((a, b) => a + b, 0)
  if (!chats) return <main className="wrap"><div className="pagehead"><h1>No results yet</h1></div><section className="box"><p>Numbers appear here after the first failed delivery.</p></section></main>
  const bars = (title: string, groups: Group[], names: Record<string, string>) => (
    <div><h2>{title}</h2>{groups.map(g => <div key={g.name} className="bar"><b>{names[g.name] ?? g.name}</b><span>{g.rescued} of {g.chats}</span><Share part={g.rescued} all={g.chats} /></div>)}</div>
  )
  return (
    <main className="wrap">
      <SampleNote />
      <div className="pagehead"><div><h1>{o.booked.missed ? `Of ${number(booked)} new deliveries, ${number(o.booked.missed)} never came` : n ? `${n.rescued} of ${n.answered} customers who answered were rescued` : 'Results'}</h1>
        <p className="lead"><span className="with-river">Read it from left to right. The wider the stream, the more orders. </span>{n && n.contacted > n.answered && `${number(n.contacted - n.answered)} have not answered: most of them are test orders from the courier’s sandbox, with nobody behind them.`}</p></div></div>
      <section className="box"><River flow={o.flow} booked={o.booked} /></section>
      <Waits waits={o.waits} />
      {n && <section className="box results">
        <dl className="figures">
          <div><dt>contacted, {n.contacted_within_30_min} within 30 minutes</dt><dd><Count>{`${number(n.contacted)}`}</Count></dd></div><div><dt>answered</dt><dd><Count>{`${number(n.answered)}`}</Count></dd></div>
          <div><dt>resolved</dt><dd><Count>{`${number(n.resolved)}`}</Count></dd></div><div><dt>rescued, of those who answered</dt><dd><Count>{`${share(n)}%`}</Count></dd></div><div><dt>usual time to resolve, goal 2 hours</dt><dd><Count>{`${length(n.minutes_to_resolve_median)}`}</Count></dd></div>
          <div><dt>booked twice</dt><dd><Count>{`${n.double_bookings}`}</Count></dd></div><div><dt>AI cost per rescue, limit ₹10</dt><dd>{n.rupees_per_rescue === null ? '–' : rupees(n.rupees_per_rescue)}</dd></div>
          <div><dt>return cost saved, at most</dt><dd><Count>{`${rupees(n.return_cost_avoided_at_most)}`}</Count></dd></div>
        </dl>
        <FridayReport n={n} />
        <details>
          <summary>By reason and language</summary>
          <div className="groups">{bars('Rescued, by reason', n.by_reason, REASONS)}{bars('Rescued, by language', n.by_language, LANGUAGES)}</div>
          <p className="small">Rescued means the customer agreed to a new delivery, a fixed address or online payment, and did not tell us later that the parcel never came. {n.groups.holdout ?? 0} orders stayed with the team, one in five, so we can compare the two.</p>
        </details>
      </section>}
      <p className="under">{!sample && <a href="?sample">See it with 312 cities</a>}</p>
    </main>
  )
}

const GOAL_MINUTES = 120
const TICKS: [number, string][] = [[1, '1 min'], [5, '5 min'], [15, '15 min'], [60, '1 hour'], [360, '6 hours'], [1440, '1 day']]

/** Every dot is one customer. Dots that would overlap move up or down, so a crowd looks like a crowd. */
function Waits({ waits }: { waits: Overview['waits'] }) {
  if (!waits.length) return null
  const x = (minutes: number) => 20 + Math.log(Math.min(2880, Math.max(1, minutes))) / Math.log(2880) * 1040, r = waits.length > 150 ? 5 : 8, placed: [number, number][] = []
  const dots = [...waits].sort((a, b) => a.minutes - b.minutes).map(w => {
    let y = 0
    for (let k = 0; k < 60; k++) { y = (k % 2 ? 1 : -1) * Math.ceil(k / 2) * r; if (placed.every(([a, b]) => (a - x(w.minutes)) ** 2 + (b - y) ** 2 >= (2 * r) ** 2)) break }
    placed.push([x(w.minutes), y])
    return { ...w, x: x(w.minutes), y }
  })
  const half = Math.max(40, ...dots.map(d => Math.abs(d.y))) + r, slow = dots.filter(d => d.minutes > GOAL_MINUTES).length, middle = dots[Math.floor(dots.length / 2)].minutes
  return (
    <section className="box waits"><h2>{slow ? `${slow} of ${dots.length} resolved orders took longer than 2 hours` : `All ${dots.length} resolved orders took less than 2 hours`}</h2>
      <p className="lead">Every dot is one customer. {middle < 1 ? 'Half took under a minute.' : `Half took less than ${length(middle)}.`}</p>
      <svg viewBox={`0 0 1080 ${half * 2 + 44}`} role="img" aria-label={`${dots.length} resolved orders, ${slow} took longer than two hours`}>
        <path className="goal" d={`M${x(GOAL_MINUTES)} 0V${half * 2 + 8}`} /><text x={x(GOAL_MINUTES) + 9} y="14">Goal: 2 hours</text>
        {dots.map((d, i) => { const dot = <circle className={d.minutes > GOAL_MINUTES ? 'slow' : ''} style={{ '--i': Math.min(i, 90) } as CSSProperties} cx={d.x} cy={half + d.y} r={r - 1}><title>{`${d.city}, ${length(d.minutes)}`}</title></circle>; return sample ? <g key={d.id}>{dot}</g> : <a key={d.id} href={`/console/${d.id}`} aria-label={`${d.city}, ${length(d.minutes)}`}>{dot}</a> })}
        <path className="axis" d={`M20 ${half * 2 + 12}H1060`} />{TICKS.map(([m, name]) => <text key={m} x={x(m)} y={half * 2 + 36} textAnchor="middle">{name}</text>)}
      </svg>
    </section>
  )
}

/** "What I want to see on Friday": the same numbers as a message Ritu can send on. */
function FridayReport({ n }: { n: Numbers }) {
  const [copied, setCopied] = useState(false)
  const today = new Date().toLocaleDateString('en-IN', { timeZone: 'Asia/Kolkata', day: 'numeric', month: 'long' })
  const best = n.by_reason.filter(g => g.chats >= 5).sort((a, b) => b.rescued / b.chats - a.rescued / a.chats)[0]
  const text = [
    `Failed deliveries, up to ${today}`, '',
    `${n.answered} of ${n.contacted} customers answered. ${n.rescued} of them were rescued (${share(n)}%). Rescued means the customer agreed to a new delivery, a fixed address or online payment.`,
    `${n.contacted_within_30_min} of ${n.contacted} customers messaged within 30 minutes.`,
    n.minutes_to_resolve_median === null ? '' : `Usual time to fix an order: ${length(n.minutes_to_resolve_median)}. Goal: under 2 hours.`,
    `Return cost saved, at most: ${rupees(n.return_cost_avoided_at_most)}.`,
    n.rupees_per_rescue === null ? '' : `AI cost per rescued order: ${rupees(n.rupees_per_rescue)}. Limit: ₹10.`,
    `Booked twice: ${n.double_bookings}.`,
    n.visits.came + n.visits.nobody + n.visits.not_received ? `We asked after the delivery: ${n.visits.came} came, ${n.visits.nobody + n.visits.not_received} did not.` : '',
    n.nobody_came ? `${n.nobody_came} ${n.nobody_came === 1 ? 'customer says' : 'customers say'} nobody came. Please ask the courier.` : '',
    n.where.desk ? `${n.where.desk} waiting for our team.` : 'Nobody is waiting for our team.', n.where.silent ? `${n.where.silent} did not answer our reminder and get a call from the team.` : '',
    best?.rescued ? `Works best for: ${REASONS[best.name]?.toLowerCase() ?? best.name} (${best.rescued} of ${best.chats}).` : '',
  ].filter((line, i) => line || i === 1).join('\n')
  return (
    <details className="friday"><summary>The Friday report</summary>
      <pre tabIndex={0}>{text}</pre>
      <div className="actions"><button className="main" onClick={() => { void navigator.clipboard.writeText(text).then(() => setCopied(true)) }}>{copied && <Tick />}{copied ? 'Copied' : 'Copy the report'}</button>
        <a className="button" href={`https://wa.me/?text=${encodeURIComponent(text)}`} target="_blank" rel="noreferrer">Send on WhatsApp</a></div>
    </details>
  )
}

const Share = ({ part, all }: { part: number; all: number }) => <i className="share"><i style={{ width: `${100 * part / Math.max(all, 1)}%` }} /></i>

const LED: [string, string][] = [['booked', 'New delivery booked'], ['online', 'Pays online'], ['address', 'Address fixed'], ['returned', 'Sent back'], ['desk', 'With your team'], ['silent', 'No answer'], ['waiting', 'Waiting for a reply'], ['stopped', 'Said STOP'], ['other', 'Closed without a booking']]
interface Part { key: string; name: string; n: number }
/** Stacks the parts of one column. Small ones keep enough room for their label. */
function column(parts: Part[], top: number, unit: number) {
  let y = top
  return parts.filter(p => p.n > 0).map(p => { const height = Math.max(p.n * unit, 3), at = { ...p, y, height }; y += Math.max(height, 34) + 14; return at })
}

/** Why it failed, what the agent did, and whether the parcel then came. The wider the stream, the more orders. */
function River({ flow, booked: visits }: Pick<Overview, 'flow' | 'booked'>) {
  const all = Object.values(flow).reduce((n, led) => n + Object.values(led).reduce((a, b) => a + b, 0), 0), unit = 300 / all
  const sum = (key: string) => Object.values(flow).reduce((n, led) => n + (led[key] ?? 0), 0)
  const why = column(Object.entries(flow).map(([key, led]) => ({ key, name: REASONS[key] ?? key, n: Object.values(led).reduce((a, b) => a + b, 0) })).sort((a, b) => b.n - a.n), 40, unit)
  const led = column(LED.map(([key, name]) => ({ key, name, n: sum(key) })), 40, unit)
  const booked = led.find(l => l.key === 'booked')
  const came = booked ? column([{ key: 'came', name: 'It came', n: visits.came }, { key: 'missed', name: 'It did not come', n: visits.missed }, { key: 'open', name: 'Not known yet', n: visits.open }], 40, unit) : []
  const height = Math.max(...[why, led, came].map(c => c.length ? c.at(-1)!.y + Math.max(c.at(-1)!.height, 34) : 0)) + 14
  const band = (x: number, a: number, to: number, b: number, h: number) => { const m = (x + to) / 2; return `M${x} ${a}C${m} ${a} ${m} ${b} ${to} ${b}v${h}C${m} ${b + h} ${m} ${a + h} ${x} ${a + h}z` }
  const from = Object.fromEntries(why.map(w => [w.key, w.y])), into = Object.fromEntries(led.map(l => [l.key, l.y]))
  const bar = (p: Part, of: number) => <div key={p.key} className={`bar ${p.key}`}><b>{p.name}</b><span>{number(p.n)}</span><Share part={p.n} all={of} /></div>
  let out = booked?.y ?? 0
  const label = (p: Part & { y: number; height: number }, x: number, end = false) => <text key={p.key} x={x} y={p.y + Math.min(Math.max(p.height, 26) / 2 + 6, p.key === 'booked' ? 28 : 999)} textAnchor={end ? 'end' : 'start'}><tspan className="n">{number(p.n)}</tspan><tspan dx="8">{p.name}</tspan></text>
  return (
    <>
      <svg className="river" viewBox={`0 0 1130 ${height}`} role="img" aria-label={`${all} failed deliveries. ${[...led, ...came].map(p => `${p.name}: ${p.n}`).join('. ')}.`}>
        <text className="head" x="214" y="18" textAnchor="end">Why it failed</text><text className="head" x="580" y="18">What the agent did</text>{came.length > 0 && <text className="head" x="930" y="18">Did it come?</text>}
        {why.flatMap(w => led.map(l => { const n = flow[w.key][l.key] ?? 0; if (!n) return null; const d = band(236, from[w.key], 560, into[l.key], n * unit); from[w.key] += n * unit; into[l.key] += n * unit; return <path key={w.key + l.key} className={l.key} d={d} /> }))}
        {came.map(v => { const d = band(570, out, 910, v.y, v.n * unit); out += v.n * unit; return <path key={v.key} className={v.key} d={d} /> })}
        {why.map(w => <rect key={w.key} className="why" x="226" y={w.y} width="10" height={w.height} rx="3" />)}{led.map(l => <rect key={l.key} className={l.key} x="560" y={l.y} width="10" height={l.height} rx="3" />)}{came.map(v => <rect key={v.key} className={v.key} x="910" y={v.y} width="10" height={v.height} rx="3" />)}
        {why.map(w => label(w, 214, true))}{led.map(l => label(l, 580))}{came.map(v => label(v, 930))}
      </svg>
      <div className="flow-small">{led.map(p => bar(p, all))}{booked && <><h3>Did the new deliveries come?</h3>{came.map(p => bar(p, booked.n))}</>}</div>
    </>
  )
}
