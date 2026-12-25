import { type CSSProperties, type ReactNode, useEffect, useState } from 'react'
import { REASONS, call, callAndKeep, deskReason, lastTime, rupees, why } from './api'
import { type Answers, CITY_SORTS, type CityStat, GOAL, type Overview, SLOTS, type Slot, ZONES, cityChoices, enough, matching, misses, percent, sampleWeek, sortCities, total, weakest, zoneOf } from './cities'
import { PauseButton, usePause } from './Console'
import { Count } from './motion'
import { ListTools, anyPicked, fromAddress, toAddress } from './Filter'
import { Icon, Summary, Tick, Town, cityName } from './parts'
import * as summary from './summary'
import { skyOf, skyline, stateOf } from './town'

const sample = new URLSearchParams(location.search).has('sample')
const cityLink = (name: string) => `/city/${encodeURIComponent(name)}${sample ? '?sample' : ''}`
const number = (n: number) => n.toLocaleString('en-IN')
const capital = (text: string) => text.charAt(0).toUpperCase() + text.slice(1)

/** The numbers of the page: from the server, or an invented week that is made here and marked as such. */
function useOverview(): [Overview | null, string] {
  const [data, setData] = useState<Overview | null>(sample ? null : lastTime('/overview'))
  const [error, setError] = useState('')
  useEffect(() => {
    if (sample) return setData(sampleWeek())
    const load = () => callAndKeep<Overview>('/overview').then(setData, e => setError(why(e)))
    void load()
    const timer = setInterval(load, 15000)
    return () => clearInterval(timer)
  }, [])
  return [data, error]
}

export const SampleNote = () => sample
  ? <p className="samplenote" role="note"><b>Sample</b><span>312 cities with invented numbers, to show how the pages grow. Nothing here is real or saved.</span><a className="button" href={location.pathname.startsWith('/city') ? '/cities' : location.pathname}>Back to the real numbers</a></p>
  : null
const SeeSample = () => sample ? null : <a href="?sample">See it with 312 cities</a>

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

const shade = (c: CityStat) => { const slot = weakest(c); return slot === null ? c.need ? 'waits' : 'few' : misses(c) ? 'missed' : 'good' }

/** Above 40 cities a list is too long to scan, so every city is one square and all of India fits on one screen. */
function India({ cities }: { cities: CityStat[] }) {
  return (
    <section className="box india">
      <h2>Which cities missed the goal?</h2>
      <Summary>{summary.map(cities)}</Summary>
      <div className="zones">{ZONES.map((name, z) => {
        const here = cities.filter(c => zoneOf(c) === z).sort((a, b) => Number(misses(b)) - Number(misses(a)) || (a.pincode ?? '').localeCompare(b.pincode ?? ''))
        return here.length ? <div key={name}><b>{name}</b>
          <div className="squares">{here.map((c, i) => <a key={c.name} href={cityLink(c.name)} style={{ '--i': i } as CSSProperties} className={shade(c)} title={`${cityName(c.name)}: ${trouble(c)}`} aria-label={`${cityName(c.name)}: ${trouble(c)}`} />)}</div></div> : null
      })}</div>
      <ul className="legend"><li className="good">Reached the goal</li><li className="missed">Missed it</li><li className="few">Too few answers</li></ul>
    </section>
  )
}

export function ByReason({ reasons, title }: { reasons: Record<string, number>; title: string }) {
  const rows = Object.entries(reasons).sort((a, b) => b[1] - a[1]), all = rows.reduce((n, [, k]) => n + k, 0)
  return <section><h2>{title}</h2><Summary>{summary.reasons(reasons)}</Summary>{rows.map(([code, n]) => <div key={code} className="bar"><b>{REASONS[code] ?? code}</b><span>{number(n)}</span><i className="share"><i style={{ width: `${100 * n / all}%` }} /></i></div>)}</section>
}

const length = (m: number | null) => m === null ? 'none yet' : m < 1 ? '< 1 min' : m < 90 ? `${Math.round(m)} min` : `${(m / 60).toFixed(1)} h`
interface Metrics { minutes_to_resolve_median: number | null; rupees_per_rescue: number | null; double_bookings: number }

/** Three things only: the one headline, what to do first, and whether we keep our promises. */
export function Today() {
  const [data, error] = useOverview(), waiting = useWaiting(''), pause = usePause(), paused = !sample && pause?.paused
  const [metrics, setMetrics] = useState<Metrics | null>(lastTime('/metrics'))
  useEffect(() => { if (!sample) callAndKeep<Metrics>('/metrics').then(setMetrics, () => {}) }, [])
  if (!data) return <p className="empty">{error || 'Counting…'}</p>
  const { cities } = data, bad = cities.filter(misses), need = cities.reduce((n, c) => n + c.need, 0), silent = cities.reduce((n, c) => n + c.silent, 0), answers = total(cities), known = enough(answers)
  const worth = waiting.length === need ? waiting.reduce((n, w) => n + w.cod_amount, 0) : 0
  const list: [string, string, string, string][] = sample ? bad.map(c => [c.name, c.name, trouble(c), cityLink(c.name)])
    : waiting.map(w => [w.id, `${w.brand}, ${rupees(w.cod_amount)}`, `${reason(w)}, ${cityName(w.city)}`, `/console/${w.id}`])
  return (
    <main className="wrap narrow">
      <SampleNote />
      <div className="pagehead"><div><h1>What needs you today?</h1><Summary page>{summary.today(cities, worth, Boolean(paused))}</Summary></div>{!sample && pause && !paused && <PauseButton />}</div>
      <section className="box today">
        <div>
          <h2>Do these first</h2>
          {list.length ? <ol className="dofirst">{list.slice(0, 4).map(([key, title, detail, href], i) => <li key={key}><div><b>{title}</b><small>{detail}</small></div><a className={`button ${i ? '' : 'main'}`} href={href} aria-label={`Open ${title}`}>Open</a></li>)}</ol>
            : <p className="lead">{paused ? 'New messages wait for you, or for the end of the pause.' : 'The agent is handling every chat.'}</p>}
          {list.length > 4 && <a className="more-link" href={sample ? '/cities?sample' : '/console'}>See all {list.length}<Icon name="goes" /></a>}
          {silent > 0 && <p className="small silent">{number(silent)} {silent === 1 ? 'customer' : 'customers'} did not answer our reminder. <a href="/console?view=silent">Phone them when there is time</a></p>}
        </div>
        <div className="kept-side">
          <h2>How is the agent doing?</h2>
          {known && <Dial answers={answers} />}
          <Summary>{summary.promises(cities)}</Summary>
          {!sample && <dl><div><dt>Usual time to fix an order</dt><dd>{length(metrics?.minutes_to_resolve_median ?? null)}</dd></div><div><dt>Booked twice</dt><dd>{metrics?.double_bookings ?? 0}</dd></div></dl>}
        </div>
      </section>
      <p className="under">{number(data.orders)} {sample ? 'failed deliveries' : 'test orders from the courier’s sandbox'} in {cities.length} {cities.length === 1 ? 'city' : 'cities'}.{!sample && ' Nobody is behind most of them, so few customers answer.'}<SeeSample /></p>
    </main>
  )
}

/** A half circle that fills up. Only shown from 5 answers. */
function Dial({ answers }: { answers: Answers }) {
  const p = percent(answers), angle = Math.PI * (1 - GOAL / 100), at = (r: number) => `${100 + r * Math.cos(angle)} ${100 - r * Math.sin(angle)}`
  return (
    <svg className="dial" viewBox="0 0 200 112" role="img" aria-label={`${p} percent`}>
      <path d="M16 100a84 84 0 0 1 168 0" /><path className="fill" pathLength={100} strokeDasharray={`${p} 200`} d="M16 100a84 84 0 0 1 168 0" /><path className="goal" d={`M${at(70)}L${at(98)}`} />
      <text x="100" y="100" textAnchor="middle">{p}%</text>
    </svg>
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

/** Until 5 customers have said if their parcel came, the columns show what we do know. */
const SO_FAR = [['Failed more than once', 'second'], ['Rescued', 'rescued'], ['No answer', 'silent']] as const
const SoFar = ({ cities }: { cities: CityStat[] }) => (
  <div className="columns sofar"><span />{SO_FAR.map(([name, key]) => <div key={key}><span>{name}<b><Count>{number(cities.reduce((n, c) => n + c[key], 0))}</Count></b></span></div>)}</div>
)

const Line = ({ c, early }: { c: CityStat; early: boolean }) => (
  <li><a href={cityLink(c.name)}><Town pincode={c.pincode} waiting={c.need > 0 && !sample} /><span className="who"><b>{cityName(c.name)}</b><small>{stateOf(c.pincode) || 'Pincode not known'}</small></span>
    <span className="failed"><b>{number(c.orders)}</b><small>failed{c.need > 0 && !sample ? `, ${c.need} need you` : ''}</small></span>{early ? SO_FAR.map(([name, key]) => <div key={key} className="kept none">{number(c[key])}<small className="slotname">{name}</small></div>) : SLOTS.map(s => <Kept key={s} slot={s} answers={c.slots[s]} />)}</a></li>
)

function Group({ title, note, cities, fold, early = false }: { title: string; note: string; cities: CityStat[]; fold: boolean; early?: boolean }) {
  const [open, setOpen] = useState(!fold)
  useEffect(() => setOpen(!fold), [fold])
  if (!cities.length) return null
  return (
    <section className="group">
      <header><div><h3>{title}</h3><small>{note}</small></div>{fold && <button onClick={() => setOpen(!open)}>{open ? 'Hide' : 'Show'}</button>}</header>
      {open && <ul className="lines">{cities.map(c => <Line key={c.name} c={c} early={early} />)}</ul>}
    </section>
  )
}

export function CitiesPage() {
  const [data, error] = useOverview()
  const [picked, pick] = useState(() => fromAddress(['going', 'state'])), [sort, setSort] = useState(new URLSearchParams(location.search).get('sort') ?? '')
  useEffect(() => toAddress('/cities', picked, { sort }), [picked, sort])
  if (!data) return <p className="empty">{error || 'Counting…'}</p>
  const { cities } = data, chosen = sortCities(matching(cities, picked), sort), own = anyPicked(picked) || sort !== '', many = cities.length > 40
  const bad = cities.filter(misses), rest = cities.filter(c => !misses(c)), judged = rest.filter(c => weakest(c) !== null), few = rest.filter(c => weakest(c) === null)
  const answered = total(data.cities)[0], early = !enough(total(data.cities))
  return (
    <main className="wrap">
      <SampleNote />
      <div className="pagehead"><div><h1>Do the promised parcels really come?</h1><p className="lead">When we promise a new delivery, we ask the customer afterwards if the parcel came. Here you see the answers for each city.</p><Summary page>{summary.promises(cities)}</Summary></div></div>
      {many && <India cities={cities} />}
      <section className="box citylist">
        <h2>{early ? 'What do we know about each city?' : 'Where and when do they not come?'}</h2>
        <Summary>{chosen.length ? summary.list(chosen) : 'No city matches what you picked.'}</Summary>
        <ListTools groups={cityChoices(cities, picked)} picked={picked} pick={pick} sort={sort} sorts={CITY_SORTS.filter(([code]) => code !== 'weak' || !early)} setSort={setSort} total={chosen.length} noun={['city', 'cities']} />
        {early ? <SoFar cities={chosen} /> : <Columns cities={chosen} />}
        {own ? <Group title={`${chosen.length} ${chosen.length === 1 ? 'city' : 'cities'}`} note={early ? 'Morning, afternoon and evening are compared from 5 answers' : `The goal is ${GOAL}% at every time of the day`} cities={chosen} fold={false} early={early} /> : <>
          <Group title={`${bad.length} ${bad.length === 1 ? 'city' : 'cities'} to look at`} note={`Under ${GOAL}% at one time of the day`} cities={bad} fold={false} />
          <Group title={`${judged.length} ${judged.length === 1 ? 'city' : 'cities'} reached the goal`} note="At every time of the day with 5 or more answers" cities={judged} fold={many} />
          <Group title={bad.length + judged.length ? `${few.length} with too few answers` : `${few.length} ${few.length === 1 ? 'city' : 'cities'}`} note={early ? 'Morning, afternoon and evening are compared from 5 answers' : 'We show a percentage from 5 answers'} cities={few} fold={many} early={early} />
        </>}
      </section>
      <p className="under">{answered > 0 && data.demo_answers > 0 && `${data.demo_answers} ${data.demo_answers === 1 ? 'answer comes' : 'answers come'} from demo chats.`}<SeeSample /></p>
    </main>
  )
}

/** One page for every city, however many there will be. */
export function CityPage({ name }: { name: string }) {
  const [data, error] = useOverview(), waiting = useWaiting(`&city=${encodeURIComponent(name)}`)
  if (!data) return <p className="empty">{error || 'Counting…'}</p>
  const c = data.cities.find(c => c.name.toLowerCase() === name.toLowerCase())
  if (!c) return <main className="wrap"><div className="pagehead"><h1>No orders from {name} yet</h1></div><a className="button" href="/cities">See all cities</a></main>
  const slot = weakest(c), bad = misses(c), best = SLOTS.filter(s => enough(c.slots[s]) && percent(c.slots[s]) >= GOAL).sort((a, b) => percent(c.slots[b]) - percent(c.slots[a]))[0], asked = total([c])[0]
  const advice: ReactNode = bad && best ? <p>{capital(best)}s work well in {c.name}: {c.slots[best][0] - c.slots[best][1]} of {c.slots[best][0]} came. When you change a booking, offer the {best}.</p>
    : bad ? <p>No time of the day works well in {c.name} yet. Please check with the courier.</p>
    : c.need ? <p>{c.need === 1 ? 'One customer is' : `${c.need} customers are`} waiting for your team.</p> : <p>{c.silent > 0 ? `${c.silent} ${c.silent === 1 ? 'customer' : 'customers'} did not answer. Phone them when there is time.` : 'Nothing to do here. The agent is handling every chat.'}</p>
  return (
    <main className="citypage">
      <div className="cityhead" style={{ background: skyOf(c.pincode) }}>
        <div className="wrap"><div><a className="link" href={`/cities${sample ? "?sample" : ""}`}><Icon name="back" />All cities</a><h1>{cityName(c.name)}</h1><p>{stateOf(c.pincode) || 'Pincode not known'}</p></div>
          <p className={bad ? 'bad' : ''}>{slot ? <><strong>{c.slots[slot][0] - c.slots[slot][1]} of {c.slots[slot][0]}</strong>{slot} parcels came{bad ? '' : ', the weakest time'}</> : <><strong><Count>{number(c.orders)}</Count></strong>failed {c.orders === 1 ? 'delivery' : 'deliveries'}</>}</p></div>
        <svg viewBox="-520 -84 1040 98" aria-hidden="true" dangerouslySetInnerHTML={{ __html: skyline(c.pincode, 1080) }} />
      </div>
      <div className="wrap">
        <SampleNote />
        <section className="box citybox">
          <div><h2>Do the parcels come here?</h2><Summary>{summary.city(c)}</Summary>
            {asked ? SLOTS.map(s => { const [n, missed] = c.slots[s]; return <div key={s} className={`bar ${enough(c.slots[s]) && percent(c.slots[s]) < GOAL ? 'desk' : ''}`}><b>{capital(s)}</b><span>{n ? `${n - missed} of ${n}` : '–'}</span><i className="share"><i style={{ width: `${n ? 100 * (n - missed) / n : 0}%` }} /></i></div> })
              : null}</div>
          <ByReason reasons={c.reasons} title="Why do deliveries fail here?" />
          <div className="next"><h2>What you can do</h2>{advice}{!sample && c.need > 0 && <a className="button main" href={waiting.length === 1 ? `/console/${waiting[0].id}` : `/console?city=${encodeURIComponent(c.name)}`}>Open the {c.need === 1 ? 'order' : `${c.need} orders`}</a>}</div>
        </section>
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
    <form className="find" role="search" onKeyDown={e => { if (e.key === 'Escape') setText('') }} onBlur={e => { if (!e.currentTarget.contains(e.relatedTarget)) setText('') }}
      onSubmit={e => { e.preventDefault(); (e.currentTarget.querySelector('.found a') as HTMLElement | null)?.click() }}>
      <Icon name="pin" /><input type="search" aria-label="Find a city, pincode or order" placeholder="City, pincode or order" value={text} onChange={e => setText(e.target.value)} />
      {found && <div className="found">{none && <p>Nothing found.</p>}
        {found.cities.map(c => <a key={c.name} href={`/city/${encodeURIComponent(c.name)}`}><Town pincode={c.pincode} /><span><b>{cityName(c.name)}</b><small>{number(c.orders)} failed deliveries</small></span></a>)}
        {found.orders.map(o => <a key={o.awb} href={o.id ? `/console/${o.id}` : `/city/${encodeURIComponent(o.city)}`}><Town pincode={o.pincode} /><span><b>Order {o.awb}</b><small>{o.brand}, {cityName(o.city)}{o.id ? '' : '. No chat yet'}</small></span></a>)}</div>}
    </form>
  )
}
