import { useEffect, useState } from 'react'
import { LANGUAGES, REASONS, call, rupees, why } from './api'
import { City, Icon, type IconName, cityName } from './parts'

interface Group { name: string; chats: number; rescued: number }
type Place = 'rescued' | 'returned' | 'waiting' | 'stopped' | 'desk' | 'other'
interface Numbers {
  contacted: number; contacted_within_30_min: number; rescued: number; rescued_percent: number | null
  minutes_to_resolve_median: number | null; minutes_to_resolve_p90: number | null; double_bookings: number
  rupees_per_rescue: number | null; nobody_came: number; return_cost_avoided_at_most: number; groups: Record<string, number>
  by_reason: Group[]; by_language: Group[]; by_city: Group[]; where: Record<Place, number>
  days: { date: string; contacted: number; fast: number; rescued: number; minutes: number | null }[]
}

const PLACES: [Place, string][] = [['rescued', 'Rescued'], ['returned', 'Sent back'], ['waiting', 'Waiting for a reply'], ['stopped', 'Said STOP'], ['desk', 'With your team'], ['other', 'Closed without a booking']]
const length = (m: number | null) => m === null ? 'none yet' : m < 1 ? '< 1 min' : m < 90 ? `${Math.round(m)} min` : `${(m / 60).toFixed(1)} h`

export function Results() {
  const [n, setN] = useState<Numbers | null>(null)
  const [error, setError] = useState('')
  useEffect(() => { call<Numbers>('/metrics').then(setN, e => setError(why(e))) }, [])
  if (!n) return <p className="empty">{error || 'Counting…'}</p>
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
        <p className="lead">Rescued means the customer agreed to a new delivery, a fixed address or online payment.</p>
        <Flow all={n.contacted} where={n.where} />
        <div className="cards">
          {card('clock', length(n.minutes_to_resolve_median), 'usual time to fix an order', n.days.map(d => d.minutes))}
          {card('once', String(n.double_bookings), 'orders booked twice by the agent')}
          {card('money', rupees(n.return_cost_avoided_at_most), 'return cost saved, at most', n.days.map(d => d.rescued * perReturn))}
          {card('send', String(n.contacted_within_30_min), 'customers messaged within 30 min', n.days.map(d => d.fast))}
        </div>
        {n.nobody_came > 0 && <p className="flag"><Icon name="bell" /><span><b>{n.nobody_came} {n.nobody_came === 1 ? 'customer says' : 'customers say'} nobody came.</b> The courier marked these as failed attempts. Worth checking with the courier.</span></p>}
        <p className="small">The courier system does not tell us if the parcel then arrived, so the saved cost is the most it can be.</p>
        <FridayReport n={n} />
        <details>
        <summary>See it by reason, city and language</summary>
        <div className="groups">
          {bars('Rescued, by reason', n.by_reason, REASONS)}
          <div><h2>Rescued, by city</h2><ul className="cities">{n.by_city.slice(0, 7).map(c => <li key={c.name}><City name={c.name} /><b>{cityName(c.name)}</b><Share part={c.rescued} all={c.chats} /><span>{c.rescued} of {c.chats}</span></li>)}</ul></div>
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

/** Where the failed deliveries went. Every order is in exactly one stream, so the streams add up. */
function Flow({ all, where }: { all: number; where: Record<Place, number> }) {
  const streams = PLACES.filter(([place]) => where[place] > 0), unit = 280 / all
  let from = 20, to = 0
  const drawn = streams.map(([place, name]) => {
    const height = Math.max(where[place] * unit, 3), a = from, b = to + 4
    from += where[place] * unit
    to += Math.max(height, 24) + 26
    return (
      <g key={place} className={place}>
        <path d={`M250 ${a}C520 ${a} 520 ${b} 780 ${b}V${b + height}C520 ${b + height} 520 ${a + where[place] * unit} 250 ${a + where[place] * unit}Z`} />
        <rect x="780" y={b} width="9" height={height} /><text x="806" y={b + height / 2 + 9}><tspan>{where[place]}</tspan><tspan dx="12">{name}</tspan></text>
      </g>
    )
  })
  return (
    <>
      <svg className="flow" viewBox={`0 -6 1130 ${Math.max(to, 306) + 4}`} role="img" aria-label={`Of ${all} failed deliveries: ${streams.map(([p, name]) => `${where[p]} ${name.toLowerCase()}`).join(', ')}`}>
        <text className="all" x="0" y="150">{all}</text><text x="0" y="180">failed deliveries</text><rect className="start" x="241" y="20" width="9" height="280" />{drawn}
      </svg>
      <div className="flow-small">{streams.map(([place, name]) => <div key={place} className={`bar ${place}`}><b>{name}</b><span>{where[place]}</span><Share part={where[place]} all={all} /></div>)}</div>
    </>
  )
}
