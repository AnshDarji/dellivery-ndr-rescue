import { useEffect, useState } from 'react'
import { LANGUAGES, REASONS, call, rupees, why } from './api'
import type { Overview } from './cities'
import { Icon, type IconName } from './parts'

interface Group { name: string; chats: number; rescued: number }
interface Numbers {
  contacted: number; contacted_within_30_min: number; rescued: number; rescued_percent: number | null
  minutes_to_resolve_median: number | null; minutes_to_resolve_p90: number | null; double_bookings: number
  rupees_per_rescue: number | null; nobody_came: number; return_cost_avoided_at_most: number; groups: Record<string, number>
  by_reason: Group[]; by_language: Group[]; where: { desk: number }; visits: Overview['visits']
  days: { date: string; contacted: number; fast: number; rescued: number; minutes: number | null }[]
}

const length = (m: number | null) => m === null ? 'none yet' : m < 1 ? '< 1 min' : m < 90 ? `${Math.round(m)} min` : `${(m / 60).toFixed(1)} h`

export function Results() {
  const [n, setN] = useState<Numbers | null>(null)
  const [flow, setFlow] = useState<Overview['flow'] | null>(null)
  const [error, setError] = useState('')
  useEffect(() => {
    call<Numbers>('/metrics').then(setN, e => setError(why(e)))
    call<Overview>('/overview').then(o => setFlow(o.flow), e => setError(why(e)))
  }, [])
  if (!n || !flow) return <p className="empty">{error || 'Counting…'}</p>
  if (!n.contacted) return <main className="wrap"><div className="pagehead"><h1>No results yet</h1></div><section className="box"><p>Numbers appear here after the first failed delivery.</p></section></main>
  const perReturn = n.rescued ? n.return_cost_avoided_at_most / n.rescued : 0
  const card = (icon: IconName, value: string, label: string, days: (number | null)[] = []) => {
    const most = Math.max(...days.map(d => d ?? 0), 1), worthIt = days.filter(Boolean).length > 1  // one bar is no trend
    return (
      <div className="inner"><p><Icon name={icon} /><strong>{value}</strong></p><span>{label}</span>
        {worthIt && <><div className="days" role="img" aria-label={`Last 7 days: ${days.map(d => d ?? 'none').join(', ')}`}>{days.map((d, i) => <i key={i} style={{ height: Math.max(3, (d ?? 0) / most * 44) }} />)}</div>
        <small>Last 7 days</small></>}</div>
    )
  }
  const bars = (title: string, groups: Group[], names: Record<string, string>) => (
    <div><h2>{title}</h2>{groups.map(g => <div key={g.name} className="bar"><b>{names[g.name] ?? g.name}</b><span>{g.rescued} of {g.chats}</span><Share part={g.rescued} all={g.chats} /></div>)}</div>
  )
  return (
    <main className="wrap">
      <div className="pagehead"><h1>{n.rescued} of {n.contacted} failed deliveries rescued</h1>{n.rescued_percent !== null && <Ring percent={n.rescued_percent} />}</div>
      <section className="box results">
        <p className="lead">Rescued means the customer agreed to a new delivery, a fixed address or online payment, and did not tell us later that the parcel never came.</p>
        {Object.keys(flow).length > 0 && <River flow={flow} visits={n.visits} />}
        <div className="cards">
          {card('clock', length(n.minutes_to_resolve_median), 'usual time to fix an order', n.days.map(d => d.minutes))}
          {card('once', String(n.double_bookings), 'orders booked twice by the agent')}
          {card('money', rupees(n.return_cost_avoided_at_most), 'return cost saved, at most', n.days.map(d => d.rescued * perReturn))}
          {card('send', String(n.contacted_within_30_min), 'customers messaged within 30 min', n.days.map(d => d.fast))}
        </div>
        {n.nobody_came > 0 && <p className="flag"><Icon name="bell" /><span><b>{n.nobody_came} {n.nobody_came === 1 ? 'customer says' : 'customers say'} nobody came.</b> The courier marked these as failed attempts. Worth checking with the courier.</span></p>}
        <p className="small">The courier system does not tell us if a parcel arrived, so we ask the customer. Until everyone has answered, the saved cost is the most it can be.</p>
        <FridayReport n={n} />
        <details>
        <summary>See it by reason and language</summary>
        <div className="groups">
          {bars('Rescued, by reason', n.by_reason, REASONS)}
          {bars('Rescued, by language', n.by_language, LANGUAGES)}
        </div>
        <dl className="more">
          <div><dt>Slowest 10% take</dt><dd>{length(n.minutes_to_resolve_p90)}</dd></div>
          <div><dt>AI cost per rescue, limit ₹10</dt><dd>{n.rupees_per_rescue === null ? 'none yet' : rupees(n.rupees_per_rescue)}</dd></div>
          <div><dt>Kept with the team to compare</dt><dd>{n.groups.holdout ?? 0}</dd></div>
        </dl>
        <p className="small">One in five new orders from the live feed stays with the team, so we can compare the two.</p>
        </details>
      </section>
    </main>
  )
}

/** "What I want to see on Friday": the same numbers as a message Ritu can send on. */
function FridayReport({ n }: { n: Numbers }) {
  const [copied, setCopied] = useState(false)
  const today = new Date().toLocaleDateString('en-IN', { timeZone: 'Asia/Kolkata', day: 'numeric', month: 'long' })
  const best = n.by_reason.filter(g => g.chats >= 5).sort((a, b) => b.rescued / b.chats - a.rescued / a.chats)[0]
  const text = [
    `Failed deliveries, up to ${today}`, '',
    `${n.rescued} of ${n.contacted} rescued (${Math.round(n.rescued_percent ?? 0)}%). Rescued means the customer agreed to a new delivery, a fixed address or online payment.`,
    `${n.contacted_within_30_min} of ${n.contacted} customers messaged within 30 minutes.`,
    n.minutes_to_resolve_median === null ? '' : `Usual time to fix an order: ${length(n.minutes_to_resolve_median)}. Goal: under 2 hours.`,
    `Return cost saved, at most: ${rupees(n.return_cost_avoided_at_most)}.`,
    n.rupees_per_rescue === null ? '' : `AI cost per rescued order: ${rupees(n.rupees_per_rescue)}. Limit: ₹10.`,
    `Booked twice: ${n.double_bookings}.`,
    n.visits.came + n.visits.nobody + n.visits.not_received ? `We asked after the delivery: ${n.visits.came} came, ${n.visits.nobody + n.visits.not_received} did not.` : '',
    n.nobody_came ? `${n.nobody_came} ${n.nobody_came === 1 ? 'customer says' : 'customers say'} nobody came. Please ask the courier.` : '',
    n.where.desk ? `${n.where.desk} waiting for our team.` : 'Nobody is waiting for our team.',
    best?.rescued ? `Works best for: ${REASONS[best.name]?.toLowerCase() ?? best.name} (${best.rescued} of ${best.chats}).` : '',
  ].filter((line, i) => line || i === 1).join('\n')
  return (
    <details className="friday"><summary>The Friday report</summary>
      <pre tabIndex={0}>{text}</pre>
      <div className="actions"><button className="main" onClick={() => { void navigator.clipboard.writeText(text).then(() => setCopied(true)) }}>{copied ? 'Copied' : 'Copy the report'}</button>
        <a className="button" href={`https://wa.me/?text=${encodeURIComponent(text)}`} target="_blank" rel="noreferrer">Send on WhatsApp</a></div>
    </details>
  )
}

const Share = ({ part, all }: { part: number; all: number }) => <i className="share"><i style={{ width: `${100 * part / Math.max(all, 1)}%` }} /></i>

const Ring = ({ percent }: { percent: number }) => (
  <svg className="ring" viewBox="0 0 120 120" role="img" aria-label={`${Math.round(percent)} percent rescued`}>
    <circle cx="60" cy="60" r="50" /><circle cx="60" cy="60" r="50" pathLength={100} strokeDasharray={`${percent} 100`} transform="rotate(-90 60 60)" /><text x="60" y="69" textAnchor="middle">{Math.round(percent)}%</text>
  </svg>
)

const LED: [string, string][] = [['booked', 'New delivery booked'], ['online', 'Pays online'], ['address', 'Address fixed'], ['returned', 'Sent back'], ['desk', 'With your team'], ['waiting', 'Waiting for a reply'], ['stopped', 'Said STOP'], ['other', 'Closed without a booking']]
interface Part { key: string; name: string; n: number }
/** Stacks the parts of one column. Small ones keep enough room for their label. */
function column(parts: Part[], top: number, unit: number) {
  let y = top
  return parts.filter(p => p.n > 0).map(p => { const height = Math.max(p.n * unit, 3), at = { ...p, y, height }; y += Math.max(height, 34) + 14; return at })
}

/** Why it failed, what the agent did, and whether the parcel then came. The wider the stream, the more orders. */
function River({ flow, visits }: { flow: Overview['flow']; visits: Overview['visits'] }) {
  const all = Object.values(flow).reduce((n, led) => n + Object.values(led).reduce((a, b) => a + b, 0), 0), unit = 300 / all
  const sum = (key: string) => Object.values(flow).reduce((n, led) => n + (led[key] ?? 0), 0)
  const why = column(Object.entries(flow).map(([key, led]) => ({ key, name: REASONS[key] ?? key, n: Object.values(led).reduce((a, b) => a + b, 0) })).sort((a, b) => b.n - a.n), 40, unit)
  const led = column(LED.map(([key, name]) => ({ key, name, n: sum(key) })), 40, unit)
  const missed = visits.nobody + visits.not_received, booked = led.find(l => l.key === 'booked')
  const came = booked ? column([{ key: 'came', name: 'It came', n: visits.came }, { key: 'missed', name: 'It did not come', n: missed }, { key: 'open', name: 'Not known yet', n: Math.max(0, booked.n - visits.came - missed) }], 40, unit) : []
  const height = Math.max(...[why, led, came].map(c => c.length ? c.at(-1)!.y + Math.max(c.at(-1)!.height, 34) : 0)) + 14
  const band = (x: number, a: number, to: number, b: number, h: number) => { const m = (x + to) / 2; return `M${x} ${a}C${m} ${a} ${m} ${b} ${to} ${b}v${h}C${m} ${b + h} ${m} ${a + h} ${x} ${a + h}z` }
  const from = Object.fromEntries(why.map(w => [w.key, w.y])), into = Object.fromEntries(led.map(l => [l.key, l.y]))
  let out = booked?.y ?? 0
  const label = (p: Part & { y: number; height: number }, x: number, end = false) => <text key={p.key} x={x} y={p.y + Math.min(Math.max(p.height, 26) / 2 + 6, p.key === 'booked' ? 28 : 999)} textAnchor={end ? 'end' : 'start'}><tspan className="n">{p.n}</tspan><tspan dx="8">{p.name}</tspan></text>
  return (
    <>
      <svg className="river" viewBox={`0 0 1130 ${height}`} role="img" aria-label={`${all} failed deliveries. ${[...led, ...came].map(p => `${p.name}: ${p.n}`).join('. ')}.`}>
        <text className="head" x="214" y="18" textAnchor="end">Why it failed</text><text className="head" x="580" y="18">What the agent did</text>{came.length > 0 && <text className="head" x="930" y="18">Did it come?</text>}
        {why.flatMap(w => led.map(l => { const n = flow[w.key][l.key] ?? 0; if (!n) return null; const d = band(236, from[w.key], 560, into[l.key], n * unit); from[w.key] += n * unit; into[l.key] += n * unit; return <path key={w.key + l.key} className={l.key} d={d} /> }))}
        {came.map(v => { const d = band(570, out, 910, v.y, v.n * unit); out += v.n * unit; return <path key={v.key} className={v.key} d={d} /> })}
        {why.map(w => <rect key={w.key} className="why" x="226" y={w.y} width="10" height={w.height} rx="3" />)}{led.map(l => <rect key={l.key} className={l.key} x="560" y={l.y} width="10" height={l.height} rx="3" />)}{came.map(v => <rect key={v.key} className={v.key} x="910" y={v.y} width="10" height={v.height} rx="3" />)}
        {why.map(w => label(w, 214, true))}{led.map(l => label(l, 580))}{came.map(v => label(v, 930))}
      </svg>
      <div className="flow-small">{[...led, ...came].map(p => <div key={p.key} className={`bar ${p.key}`}><b>{p.name}</b><span>{p.n}</span><Share part={p.n} all={all} /></div>)}</div>
    </>
  )
}
