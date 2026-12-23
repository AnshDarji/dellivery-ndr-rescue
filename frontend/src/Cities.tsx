import { type ReactNode, useEffect, useState } from 'react'
import { REASONS, call, deskReason, rupees, why } from './api'
import { type Answers, type CityStat, GOAL, type Overview, SLOTS, type Slot, ZONES, enough, misses, percent, sampleWeek, total, weakest, zoneOf } from './cities'
import { Icon, Tick, Town, cityName } from './parts'
import { skyOf, skyline, stateOf } from './town'

const sample = new URLSearchParams(location.search).has('sample')
const cityLink = (name: string) => `/city/${encodeURIComponent(name)}${sample ? '?sample' : ''}`
const number = (n: number) => n.toLocaleString('en-IN')
const capital = (text: string) => text.charAt(0).toUpperCase() + text.slice(1)

/** The numbers of the page: from the server, or an invented week that is made here and marked as such. */
function useOverview(): [Overview | null, string] {
  const [data, setData] = useState<Overview | null>(null)
  const [error, setError] = useState('')
  useEffect(() => {
    if (sample) return setData(sampleWeek())
    const load = () => call<Overview>('/overview').then(setData, e => setError(why(e)))
    void load()
    const timer = setInterval(load, 15000)
    return () => clearInterval(timer)
  }, [])
  return [data, error]
}

const SampleNote = () => sample
  ? <p className="samplenote" role="note"><b>Sample</b><span>312 cities with invented numbers, to show how the pages grow. Nothing here is real or saved.</span><a className="button" href={location.pathname.startsWith('/city') ? '/cities' : location.pathname}>Back to the real numbers</a></p>
  : null
const SeeSample = () => sample ? null : <a className="button" href="?sample">See it with 312 cities</a>

/** What the most urgent thing in this city is, in one line. */
function trouble(c: CityStat): string {
  const slot = weakest(c)
  if (slot && misses(c)) return `${c.slots[slot][1]} of ${c.slots[slot][0]} ${slot} parcels did not come`
  if (c.broken) return `${c.broken} promised ${c.broken === 1 ? 'parcel' : 'parcels'} did not come`
  return c.need ? `${c.need} ${c.need === 1 ? 'order needs' : 'orders need'} you` : `${number(c.orders)} failed ${c.orders === 1 ? 'delivery' : 'deliveries'}`
}

interface Waiting { id: string; city: string; pincode: string | null; brand: string; cod_amount: number; desk_reason: string | null; mode: string; channel: string }
const useWaiting = (query: string) => {
  const [rows, setRows] = useState<Waiting[]>([])
  useEffect(() => { if (!sample) call<Waiting[]>(`/conversations?state=desk${query}`).then(all => setRows(all.filter(w => w.channel !== 'eval')), () => {}) }, [query])  // the judges' test chats are not this team's work
  return rows
}
const reason = (w: Waiting) => w.mode === 'human' ? 'You are handling this' : deskReason(w.desk_reason ?? '')

const Do = ({ pincode, title, detail, href, first }: { pincode: string | null; title: string; detail: string; href: string; first: boolean }) => (
  <li><Town pincode={pincode} /><div><b>{title}</b><small>{detail}</small></div><a className={`button ${first ? 'main' : ''}`} href={href} aria-label={`Open ${title}`}>Open</a></li>
)

const shade = (c: CityStat) => { const slot = weakest(c); return slot === null ? c.need ? 'waits' : 'few' : misses(c) ? 'missed' : percent(c.slots[slot]) < 80 ? 'fair' : 'good' }

/** Up to 40 cities each get a card. Above that every city is one square, so all of India still fits on one screen. */
function AllCities({ cities }: { cities: CityStat[] }) {
  if (cities.length <= 40) return (
    <ul className="towns">{cities.map(c => <li key={c.name}><a href={cityLink(c.name)} className={misses(c) || c.need ? 'waits' : ''}><Town pincode={c.pincode} /><b>{cityName(c.name)}</b><small>{number(c.orders)} failed</small>{c.need > 0 && <em>{c.need} need you</em>}</a></li>)}</ul>
  )
  return (
    <>
      <ul className="legend"><li className="good">80% and more came</li><li className="fair">70 to 79%</li><li className="missed">Missed the goal</li><li className="few">Too few answers</li></ul>
      <div className="zones">{ZONES.map((name, z) => {
        const here = cities.filter(c => zoneOf(c) === z).sort((a, b) => Number(misses(b)) - Number(misses(a)) || (a.pincode ?? '').localeCompare(b.pincode ?? '')), bad = here.filter(misses).length
        return here.length ? <div key={name}><b>{name}</b><small>{here.length} cities{bad > 0 && <em>, {bad} missed</em>}</small>
          <div className="squares">{here.map(c => <a key={c.name} href={cityLink(c.name)} className={shade(c)} title={`${cityName(c.name)}: ${trouble(c)}`} aria-label={`${cityName(c.name)}: ${trouble(c)}`} />)}</div></div> : null
      })}</div>
    </>
  )
}

const HOURS = [8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21]
const hour = (h: number) => `${h % 12 || 12} ${h < 12 ? 'am' : 'pm'}`

/** When deliveries fail. The two worst hours in a row are marked, but only if they really stand out from the rest. */
function ByHour({ hours }: { hours: number[] }) {
  const most = Math.max(...hours, 1), pair = (h: number) => hours[h] + (hours[h + 1] ?? 0), top = HOURS.slice(0, -1).sort((a, b) => pair(b) - pair(a))[0], all = hours.reduce((a, b) => a + b, 0)
  if (!all) return null
  const clear = pair(top) > 1.5 * 2 * all / 24 && pair(top) > 1.5 * 2 * all / HOURS.length
  return (
    <section className="box"><h2>When deliveries fail</h2>
      <div className="hours" role="img" aria-label={HOURS.map(h => `${hour(h)}: ${hours[h]}`).join(', ')}>
        {HOURS.map(h => <div key={h} className={clear && (h === top || h === top + 1) ? 'top' : ''}><i style={{ height: `${100 * hours[h] / most}%` }} /><small>{h % 12 || 12}</small></div>)}
      </div>
      <p className="small">{clear ? `${Math.round(100 * pair(top) / all)}% fail between ${hour(top)} and ${hour(top + 2)}.` : 'No time of the day stands out.'}</p>
    </section>
  )
}

export function ByReason({ reasons, title }: { reasons: Record<string, number>; title: string }) {
  const rows = Object.entries(reasons).sort((a, b) => b[1] - a[1]), all = rows.reduce((n, [, k]) => n + k, 0)
  return <section className="box"><h2>{title}</h2>{rows.map(([code, n]) => <div key={code} className="bar"><b>{REASONS[code] ?? code}</b><span>{number(n)}</span><i className="share"><i style={{ width: `${100 * n / all}%` }} /></i></div>)}</section>
}

const length = (m: number | null) => m === null ? 'none yet' : m < 1 ? '< 1 min' : m < 90 ? `${Math.round(m)} min` : `${(m / 60).toFixed(1)} h`
interface Metrics { minutes_to_resolve_median: number | null; rupees_per_rescue: number | null; double_bookings: number }

export function Today() {
  const [data, error] = useOverview(), waiting = useWaiting('')
  const [metrics, setMetrics] = useState<Metrics | null>(null)
  useEffect(() => { if (!sample) call<Metrics>('/metrics').then(setMetrics, () => {}) }, [])
  if (!data) return <p className="empty">{error || 'Counting…'}</p>
  const { cities } = data, bad = cities.filter(misses), need = cities.reduce((n, c) => n + c.need, 0), answers = total(cities), few = cities.filter(c => weakest(c) === null).length
  const headline = bad.length ? `${bad.length} of ${cities.length} cities need you` : need ? `${number(need)} ${need === 1 ? 'order needs' : 'orders need'} you` : 'Nothing needs you right now'
  const tiles: [string, string, string][] = [
    ['Promises kept', enough(answers) ? `${percent(answers)}%` : answers[0] ? `${answers[0] - answers[1]} of ${answers[0]}` : 'No answers yet', answers[0] ? `${number(answers[0] - answers[1])} of ${number(answers[0])} promised parcels came` : 'We ask after the promised time'],
    ...(sample ? SLOTS.map((s): [string, string, string] => [capital(s), `${percent(total(cities, s))}%`, 'of promised parcels came']) : [
      ['Usual time to fix an order', length(metrics?.minutes_to_resolve_median ?? null), 'Goal: under 2 hours'],
      ['AI cost for each rescue', metrics?.rupees_per_rescue == null ? 'none yet' : rupees(metrics.rupees_per_rescue), 'Limit: ₹10'],
      ['Booked twice', String(metrics?.double_bookings ?? 0), 'by the agent'],
    ] as [string, string, string][]),
  ]
  return (
    <main className="wrap">
      <SampleNote />
      <div className="pagehead"><div><h1>{headline}</h1><p className="lead">{sample ? `${cities.length - bad.length - few} cities reached the ${GOAL}% goal. ${few} have too few answers to judge.`
        : `${number(data.orders)} failed deliveries in ${cities.length} ${cities.length === 1 ? 'city' : 'cities'}. The agent wrote to ${number(data.contacted)} of these customers.`}</p></div><SeeSample /></div>
      <div className="today">
        <section className="box"><h2>{cities.length > 40 ? 'All of India, one square per city' : 'Your cities'}</h2><AllCities cities={cities} /></section>
        <section className="box dofirst"><h2>Do these first</h2>
          {sample ? <ul>{bad.slice(0, 5).map((c, i) => <Do key={c.name} first={!i} pincode={c.pincode} title={c.name} detail={trouble(c)} href={cityLink(c.name)} />)}</ul>
            : waiting.length ? <ul>{waiting.slice(0, 5).map((w, i) => <Do key={w.id} first={!i} pincode={w.pincode} title={`${cityName(w.city)}, ${rupees(w.cod_amount)}`} detail={`${w.brand}. ${reason(w)}`} href={`/console/${w.id}`} />)}</ul>
              : <p className="lead">Nobody is waiting. The agent is handling every chat.</p>}
          {!sample && waiting.length > 5 && <a href="/console">See all {waiting.length}</a>}{sample && bad.length > 5 && <a href="/cities?sample">See all {bad.length}</a>}
        </section>
      </div>
      <div className="cards tiles">{tiles.map(([title, value, note]) => <section className="box" key={title}><h3>{title}</h3><strong>{value}</strong><small>{note}</small></section>)}</div>
      <div className="pair"><ByHour hours={data.hours} /><ByReason reasons={data.reasons} title="Why they fail" /></div>
      {data.demo_answers > 0 && <p className="small">{data.demo_answers} of the answers {data.demo_answers === 1 ? 'comes' : 'come'} from demo chats on this website.</p>}
    </main>
  )
}

/** One promise figure. With few answers it shows the count and no percentage: 1 of 2 is not "50%". */
function Kept({ answers, slot }: { answers: Answers; slot: Slot }) {
  const [asked, missed] = answers, label = <span className="slotname">{capital(slot)}</span>
  if (!asked) return <div className="kept none">{label}<small title="No answers yet">–</small></div>
  if (!enough(answers)) return <div className="kept few">{label}<small>{asked - missed} of {asked} came</small></div>
  const p = percent(answers)
  return <div className={`kept ${p < 40 ? 'bad' : p < GOAL ? 'missed' : ''}`}>{label}<b>{p}%</b><small>{asked - missed} of {asked}</small>{p >= GOAL && <Tick />}</div>
}

const SKY: Record<Slot, ReactNode> = {
  morning: <><path d="M3 21h26M8 21a8 8 0 0 1 16 0z" /><path className="ray" d="M16 9V5M8.500 12 6 9.500M23.500 12 26 9.500" /></>,
  afternoon: <><circle cx="16" cy="16" r="7" /><path className="ray" d="M16 5V2M16 30v-3M5 16H2M30 16h-3M8.200 8.200 6 6M26 26l-2.200-2.200M8.200 23.800 6 26M26 6l-2.200 2.200" /></>,
  evening: <path d="M20 6a11 11 0 1 0 6 16A9.500 9.500 0 0 1 20 6z" />,
}
/** The three columns: sunrise, noon and moon, with the figure for all cities together. */
const Columns = ({ cities }: { cities: CityStat[] }) => (
  <div className="columns"><span />{SLOTS.map(s => { const a = total(cities, s); return <div key={s}><svg viewBox="0 0 32 32" aria-hidden="true">{SKY[s]}</svg><span>{capital(s)}<b>{enough(a) ? `${percent(a)}%` : a[0] ? `${a[0] - a[1]} of ${a[0]}` : 'No answers yet'}</b></span></div> })}</div>
)

const Line = ({ c }: { c: CityStat }) => (
  <li><a href={cityLink(c.name)}><Town pincode={c.pincode} waiting={c.need > 0 && !sample} /><span className="who"><b>{cityName(c.name)}</b><small>{stateOf(c.pincode) || 'Pincode not known'}</small></span>
    <span className="failed"><b>{number(c.orders)}</b><small>failed{c.need > 0 && !sample ? `, ${c.need} need you` : ''}</small></span>{SLOTS.map(s => <Kept key={s} slot={s} answers={c.slots[s]} />)}</a></li>
)

function Group({ title, note, cities, fold }: { title: string; note: string; cities: CityStat[]; fold: boolean }) {
  const [open, setOpen] = useState(!fold)
  useEffect(() => setOpen(!fold), [fold])
  if (!cities.length) return null
  return (
    <section className="group">
      <header><div><h3>{title}</h3><small>{note}</small></div>{!open && <span className="pile" aria-hidden="true">{cities.slice(0, 11).map(c => <Town key={c.name} pincode={c.pincode} />)}</span>}{fold && <button onClick={() => setOpen(!open)}>{open ? 'Hide' : 'Show'}</button>}</header>
      {open && <ul className="lines">{cities.map(c => <Line key={c.name} c={c} />)}</ul>}
    </section>
  )
}

/** The headline is worked out from the answers, so it only says what is true today. */
function story(cities: CityStat[]): string {
  const known = SLOTS.map(s => [s, total(cities, s)] as const).filter(([, a]) => a[0] >= 20).sort((a, b) => percent(b[1]) - percent(a[1]))
  const best = known[0], worst = known.at(-1)
  return best && worst && percent(best[1]) >= GOAL && percent(worst[1]) < percent(best[1]) - 10 && cities.some(c => misses(c) && weakest(c) === worst[0]) ? `${capital(best[0])}s hold. ${capital(worst[0])}s slip.` : 'How every city is doing'
}

export function CitiesPage() {
  const [data, error] = useOverview()
  const [zone, setZone] = useState(-1)
  const [search, setSearch] = useState('')
  if (!data) return <p className="empty">{error || 'Counting…'}</p>
  const words = search.trim().toLowerCase(), many = data.cities.length > 40
  const cities = data.cities.filter(c => (zone < 0 || zoneOf(c) === zone) && (!words || c.name.toLowerCase().includes(words) || c.pincode?.startsWith(words)))
  const bad = cities.filter(misses), rest = cities.filter(c => !misses(c)), judged = rest.filter(c => weakest(c) !== null), few = rest.filter(c => weakest(c) === null)
  const answered = total(data.cities)[0]
  return (
    <main className="wrap">
      <SampleNote />
      <div className="pagehead"><div><h1>{story(data.cities)}</h1><p className="lead">{answered ? `How many promised parcels really came, city by city. The goal is ${GOAL}%.` : 'After every promised delivery we ask the customer if the parcel came. The answers appear here.'}</p></div><SeeSample /></div>
      <div className="filters citybar">
        <input type="search" aria-label="Find a city or pincode" placeholder="City or pincode" value={search} onChange={e => setSearch(e.target.value)} />
        {many && <select aria-label="Part of India" value={zone} onChange={e => setZone(Number(e.target.value))}><option value={-1}>All of India ({data.cities.length})</option>{ZONES.map((name, z) => [name, z, data.cities.filter(c => zoneOf(c) === z).length] as const).filter(([, , n]) => n).map(([name, z, n]) => <option key={name} value={z}>{name} ({n})</option>)}</select>}
      </div>
      <section className="box citylist">
        {cities.length === 0 ? <p className="empty">No city matches.</p> : <Columns cities={data.cities} />}
        <Group title={`${bad.length} ${bad.length === 1 ? 'city' : 'cities'} to look at`} note={`Under ${GOAL}% at one time of the day`} cities={bad} fold={false} />
        <Group title={`${judged.length} ${judged.length === 1 ? 'city' : 'cities'} reached the goal`} note="At every time of the day with 5 or more answers" cities={judged} fold={many && !words} />
        <Group title={bad.length + judged.length ? `${few.length} with too few answers` : `${few.length} ${few.length === 1 ? 'city' : 'cities'}`} note="We show a percentage from 5 answers" cities={few} fold={many && !words} />
      </section>
      {data.demo_answers > 0 && <p className="small">{data.demo_answers} of the answers {data.demo_answers === 1 ? 'comes' : 'come'} from demo chats on this website.</p>}
    </main>
  )
}

/** One page for every city, however many there will be. */
export function CityPage({ name }: { name: string }) {
  const [data, error] = useOverview(), waiting = useWaiting(`&city=${encodeURIComponent(name)}`)
  if (!data) return <p className="empty">{error || 'Counting…'}</p>
  const c = data.cities.find(c => c.name.toLowerCase() === name.toLowerCase())
  if (!c) return <main className="wrap"><div className="pagehead"><h1>No orders from {name} yet</h1></div><a className="button" href="/cities">See all cities</a></main>
  const slot = weakest(c), bad = misses(c), best = SLOTS.filter(s => enough(c.slots[s]) && percent(c.slots[s]) >= 80).sort((a, b) => percent(c.slots[b]) - percent(c.slots[a]))[0], asked = total([c])[0]
  const advice: ReactNode = bad && best ? <p>{capital(best)}s work well in {c.name}: {c.slots[best][0] - c.slots[best][1]} of {c.slots[best][0]} came. When you change a booking, offer the {best}.</p>
    : bad ? <p>No time of the day works well in {c.name} yet. Please check with the courier.</p>
    : c.need ? <p>{c.need === 1 ? 'One customer is' : `${c.need} customers are`} waiting for your team.</p> : <p>Nothing to do here. The agent is handling every chat.</p>
  return (
    <main className="citypage">
      <div className="cityhead" style={{ background: skyOf(c.pincode) }}>
        <div className="wrap"><div><a href={`/cities${sample ? '?sample' : ''}`}>‹ All cities</a><h1>{cityName(c.name)}</h1><p>{stateOf(c.pincode) || 'Pincode not known'}</p></div>
          <p className={bad ? 'bad' : ''}>{slot ? <><strong>{c.slots[slot][0] - c.slots[slot][1]} of {c.slots[slot][0]}</strong>{slot} parcels came{bad ? '' : ', the weakest time'}</> : <><strong>{number(c.orders)}</strong>failed {c.orders === 1 ? 'delivery' : 'deliveries'}</>}</p></div>
        <svg viewBox="-360 -78 720 92" preserveAspectRatio="xMidYMax slice" aria-hidden="true" dangerouslySetInnerHTML={{ __html: skyline(c.pincode, 760) }} />
      </div>
      <div className="wrap">
        <SampleNote />
        <div className="threes">
          <section className="box"><h2>Did the parcels come?</h2>
            {asked ? SLOTS.map(s => { const [n, missed] = c.slots[s]; return <div key={s} className={`bar ${n && enough(c.slots[s]) && percent(c.slots[s]) < GOAL ? 'desk' : ''}`}><b>{capital(s)}</b><span>{n ? `${n - missed} of ${n}` : 'no answers yet'}</span><i className="share goal"><i style={{ width: `${n ? 100 * (n - missed) / n : 0}%` }} /></i></div> })
              : <p className="lead">No answers yet. We ask every customer once, after the promised time.</p>}
            {asked > 0 && <p className="small">The dark line is the {GOAL}% goal.</p>}</section>
          <ByReason reasons={c.reasons} title="Why they fail" />
          <section className={`box ${bad || c.need && !sample ? 'act' : ''}`}><h2>What you can do</h2>{advice}{!sample && c.need > 0 && <a className="button main" href={`/console?city=${encodeURIComponent(c.name)}`}>Open the {c.need === 1 ? 'order' : `${c.need} orders`}</a>}<p className="small">{number(c.second)} of {number(c.orders)} already failed twice.</p></section>
        </div>
        {waiting.length > 0 && <section className="box"><h2>Orders that need a person</h2><ul className="dofirst">{waiting.slice(0, 8).map((w, i) => <Do key={w.id} first={!i} pincode={w.pincode} title={`${w.brand}, ${rupees(w.cod_amount)}`} detail={reason(w)} href={`/console/${w.id}`} />)}</ul></section>}
      </div>
    </main>
  )
}

interface Found { cities: { name: string; pincode: string | null; orders: number }[]; orders: { awb: string; city: string; pincode: string | null; brand: string; id: string | null }[] }

/** One box for a city, a pincode or an order number. */
export function Find() {
  const [text, setText] = useState('')
  const [found, setFound] = useState<Found | null>(null)
  useEffect(() => {
    if (text.trim().length < 2) return setFound(null)
    let current = true
    const wait = setTimeout(() => { call<Found>(`/find?q=${encodeURIComponent(text)}`).then(f => { if (current) setFound(f) }, () => {}) }, 200)
    return () => { current = false; clearTimeout(wait) }
  }, [text])
  const none = found && !found.cities.length && !found.orders.length
  return (
    <div className="find" onKeyDown={e => { if (e.key === 'Escape') setText('') }}>
      <Icon name="pin" /><input type="search" aria-label="Find a city, pincode or order" placeholder="Find a city, pincode or order" value={text} onChange={e => setText(e.target.value)} />
      {found && <div className="found">{none && <p>Nothing found.</p>}
        {found.cities.map(c => <a key={c.name} href={`/city/${encodeURIComponent(c.name)}`}><Town pincode={c.pincode} /><span><b>{cityName(c.name)}</b><small>{number(c.orders)} failed deliveries</small></span></a>)}
        {found.orders.map(o => <a key={o.awb} href={o.id ? `/console/${o.id}` : `/city/${encodeURIComponent(o.city)}`}><Town pincode={o.pincode} /><span><b>Order {o.awb}</b><small>{o.brand}, {cityName(o.city)}{o.id ? '' : '. No chat yet'}</small></span></a>)}</div>}
    </div>
  )
}
