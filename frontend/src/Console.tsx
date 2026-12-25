import { type FormEvent, type ReactNode, useCallback, useEffect, useRef, useState } from 'react'
import { ApiError, EVENTS, LANGUAGES, OUTCOMES, REASONS, REQUESTS, VISITS, ago, call, callAndKeep, day, deskReason, lastTime, rupees, time, why } from './api'
import { Bubbles, type Message } from './Chat'
import { type Choice, type Group, ListTools, anyPicked, fromAddress, toAddress } from './Filter'
import { Icon, Tick, Town, cityName } from './parts'
import * as summary from './summary'
import { type Step, StepLine, actionName, describe } from './Steps'
import { stateOf } from './town'

interface Row {
  id: string; awb: string; brand: string; reason: string; city: string; language: string; attempt: number; cod_amount: number
  phone: string; state: string; mode: string; outcome: string | null; desk_reason: string | null; failed_at: string; updated_at: string; at_risk: number; nobody_came: boolean; called: boolean; pincode: string | null; visit: string | null; said: string; requests: string[]
}
interface Booking { date: string; slot: string }
interface TeamReply { means: string; text: string }
interface Rules { tone: string; actions: string[]; calls: boolean }
interface Detail extends Row { replies: TeamReply[]; rules: Rules; messages: Message[]; steps: Step[]; booked: Booking | null; writes: { key: string; action: string; status: string; tries: number }[] }
interface Tms { status: string; next_attempt: Booking | null; timeline: { at: string; event: string }[] }

interface PauseState { paused: boolean; until: string | null; waiting: string[] }
const setPause = (on: boolean) => call('/pause', { on }).then(() => location.reload())

export function usePause(): PauseState | null {
  const [now, setNow] = useState<PauseState | null>(null)
  useEffect(() => {
    const load = () => { call<PauseState>('/pause').then(setNow, () => {}) }
    load()
    const timer = setInterval(load, 10000)
    return () => clearInterval(timer)
  }, [])
  return now
}

/** On every team page while the agent is paused, so nobody forgets it. */
export function PauseNote() {
  const now = usePause()
  const [error, setError] = useState('')
  if (!now?.paused) return null
  const n = now.waiting.length
  return (
    <div className="wrap"><p className="samplenote" role="status"><b>Agent paused</b>
      <span>It sends nothing and books nothing. STOP still works.{n > 0 && <> {n} {n === 1 ? 'customer waits' : 'customers wait'} for an answer: <a href={`/console/${now.waiting[0]}`}>open the first</a>.</>}{now.until && ` On this test site it starts again at ${time(now.until)}.`}{error && ` ${error}`}</span>
      <button onClick={() => setPause(false).catch(e => setError(why(e)))}>Start it again</button></p></div>
  )
}

/** The switch for a bad day. One question first, because it stops the agent for everybody. */
export function PauseButton() {
  const [asking, setAsking] = useState(false)
  const [error, setError] = useState('')
  if (!asking) return <button className="careful" onClick={() => setAsking(true)}><Icon name="pause" />Pause the agent</button>
  return (
    <p className="askpause"><span>{error || 'Stop all messages, calls and bookings?'}</span>
      <button className="careful" onClick={() => setPause(true).catch(e => setError(why(e)))}>Yes, pause</button><button onClick={() => setAsking(false)}>No</button></p>
  )
}

const VIEWS = [['desk', 'Needs you'], ['silent', 'No answer'], ['active', 'In progress'], ['done', 'Finished'], ['tests', 'Test chats'], ['', 'All']] as const  // tests: chats through the judges' hooks
/** No answer to the message, the reminder and the call. They come after everybody who is waiting for an answer. */
const silent = (r: Row) => r.state === 'handed_off' && r.mode === 'agent' && r.desk_reason === 'no_reply'
const needsYou = (r: Row) => !silent(r) && (r.state === 'handed_off' || r.mode === 'human' || r.state === 'done' && r.desk_reason !== null || r.desk_reason === 'wish_after_stop')
const booking = (b: Booking) => `${day(b.date)}, ${b.slot}`

/** What is going on with an order, in one line. */
const status = (r: Row) => r.mode === 'human' ? 'You are handling this'
  : r.state === 'done' && r.desk_reason === 'book_delivery' ? 'Delivery still to be booked'
  : r.desk_reason ? deskReason(r.desk_reason) : r.state === 'active' ? 'Waiting for the customer' : OUTCOMES[r.outcome ?? 'open'] ?? r.outcome ?? ''

const SORTS: [string, string][] = [['urgent', 'Most urgent'], ['newest', 'Newest first'], ['oldest', 'Longest waiting'], ['value', 'Highest value'], ['value_low', 'Lowest value'], ['city', 'City, A to Z']]
type Counts = Record<string, number> & { oldest: string | null }
type Counted = Record<'reason' | 'language' | 'brand' | 'city', Record<string, number>> & { total: number }
/** What the filter offers. Reasons and languages are always all there, brands and cities as they come. */
function groupsOf(found: Counted | null): Group[] {
  const list = (n: Record<string, number> = {}, names: Record<string, string> = {}, label = (v: string) => v): Choice[] =>
    [...new Set([...Object.keys(n), ...Object.keys(names)])].map(value => ({ value, label: names[value] ?? label(value), n: n[value] ?? 0 }))
  return [{ key: 'reason', title: 'Why it failed', choices: list(found?.reason, REASONS) }, { key: 'language', title: 'Language', choices: list(found?.language, LANGUAGES) },
    { key: 'brand', title: 'Brand', choices: list(found?.brand) }, { key: 'city', title: 'City', choices: list(found?.city, {}, cityName) }]
}

/** Minutes until an order is over the client's goal of 2 hours. Below zero it is late. */
const left = (r: { failed_at: string }) => summary.GOAL_MINUTES - Math.round((Date.now() - Date.parse(r.failed_at)) / 60000)
function Goal({ minutes }: { minutes: number }) {
  return <span className={`goal ${minutes < 0 ? 'late' : minutes < 45 ? 'soon' : ''}`}>{summary.untilGoal(minutes)}</span>
}

type Start = '' | 'reply' | 'change'
/** The one button of a row: the step that most likely settles this order. */
function nextStep(r: Row): [string, Start] {
  if (!needsYou(r) || r.state === 'opted_out') return ['Open', '']
  if (['change_after_done', 'promise_broken'].includes(r.desk_reason ?? '')) return ['Change time', 'change']
  if (['wish_after_stop', 'book_delivery', 'opt_out_not_saved', 'write_outcome_unknown', 'changed_while_unknown', 'already_done_differently'].includes(r.desk_reason ?? '')) return ['Open', '']
  return ['Reply', 'reply']
}

/** The list as a file for a spreadsheet. A cell that starts like a formula gets a ' in front, so that no program runs it. */
function exportList(rows: Row[]) {
  const cell = (v: string | number) => `"${String(v).replace(/^[=+\-@]/, "'$&").replaceAll('"', '""')}"`
  const lines = [['Order', 'Brand', 'City', 'What they need', 'Failed because', 'Language', 'Value', 'Failed at'], ...rows.map(r => [r.awb, r.brand, cityName(r.city), status(r), REASONS[r.reason], LANGUAGES[r.language], r.cod_amount, time(r.failed_at)])]
  const link = document.createElement('a')
  link.href = URL.createObjectURL(new Blob(['\ufeff' + lines.map(l => l.map(cell).join(',')).join('\r\n')], { type: 'text/csv' }))
  link.download = 'orders.csv'
  link.click()
  URL.revokeObjectURL(link.href)
}

const PAGE = 25
export function Desk() {
  const [selected, setSelected] = useState<string | null>(location.pathname.split('/')[2] ?? null)
  const [start, setStart] = useState<Start>('')
  const asked = new URLSearchParams(location.search).get('view')
  const [view, setView] = useState<string>(asked === 'all' ? '' : asked ?? (selected ? '' : 'desk'))
  const [picked, pick] = useState(() => fromAddress(['reason', 'language', 'brand', 'city']))
  const [sorted, setSorted] = useState(new URLSearchParams(location.search).get('sort') ?? '')  // empty: the usual order of the list that is open
  const sort = SORTS.some(([code]) => code === sorted) ? sorted : ['desk', 'silent'].includes(view) ? 'urgent' : 'newest'
  const [words, setWords] = useState(''), [search, setSearch] = useState('')
  const [found, setFound] = useState<Counted | null>(null)
  const [rows, setRows] = useState<Row[] | null>(null)
  const [counts, setCounts] = useState<Counts | null>(lastTime('/counts'))
  const [metrics, setMetrics] = useState<summary.Numbers | null>(lastTime('/metrics'))
  const [page, setPage] = useState(0)
  const [error, setError] = useState('')
  const latest = useRef('')

  const load = useCallback(() => {
    callAndKeep<Counts>('/counts').then(setCounts, () => {})
    const query = new URLSearchParams([['state', view], ['search', search], ...Object.entries(picked).flatMap(([key, values]) => values.map(v => [key, v]))]), asked = `${query}`
    latest.current = asked + sort
    const still = () => latest.current === asked + sort  // a slow answer to an earlier choice is thrown away
    call<Counted>(`/choices?${asked}`).then(f => { if (still()) setFound(f) }, () => {})
    call<Row[]>(`/conversations?${asked}&sort=${sort}`).then(r => { if (still()) { setRows(r); setError('') } }, e => setError(why(e)))
  }, [view, picked, sort, search])
  useEffect(() => {
    load()
    const timer = setInterval(load, 5000)
    return () => clearInterval(timer)
  }, [load])
  useEffect(() => { callAndKeep<summary.Numbers>('/metrics').then(setMetrics, () => {}) }, [])
  useEffect(() => { const wait = setTimeout(() => setSearch(words.trim()), 250); return () => clearTimeout(wait) }, [words])
  useEffect(() => setPage(0), [view, picked, sort, search])
  useEffect(() => toAddress(selected ? `/console/${selected}` : '/console', picked, { view: view === 'desk' && !selected ? '' : view || 'all', sort: sorted }), [selected, picked, view, sorted])
  // The back button of the browser goes from an order to the list.
  useEffect(() => {
    const back = () => { setStart(''); setSelected(location.pathname.split('/')[2] ?? null) }
    addEventListener('popstate', back)
    return () => removeEventListener('popstate', back)
  }, [])

  function open(id: string | null, first: Start = '') {
    history.pushState(null, '', id ? `/console/${id}` : '/console')
    setStart(first)
    setSelected(id)
    scrollTo({ top: 0, behavior: 'instant' })
  }

  const name = VIEWS.find(([code]) => code === view)?.[1] ?? 'All'
  if (selected) {
    const at = rows?.findIndex(r => r.id === selected) ?? -1, step = (to: number) => rows?.[to] && (() => open(rows[to].id))
    return (
      <main className="wrap workspace">
        <nav className="crumbs" aria-label="Where you are"><button className="plain" onClick={() => open(null)}>Orders</button><Icon name="next" /><button className="plain" onClick={() => open(null)}>{name}</button>
          {at >= 0 && <span className="turnpage"><span>{at + 1} of {rows!.length}</span><Turn name="previous" label="Previous order" go={step(at - 1)} /><Turn name="next" label="Next order" go={step(at + 1)} /></span>}</nav>
        <Case key={selected} id={selected} start={start} close={() => open(null)} changed={load} />
      </main>
    )
  }

  const filtered = anyPicked(picked) || search !== '', shown = rows?.slice(page * PAGE, (page + 1) * PAGE) ?? [], waits = ['desk', 'silent'].includes(view)
  return (
    <main className="wrap workspace">
      <div className="deskhead">
        <div><h1>Orders</h1><p>{summary.orders(view, counts ?? {}, found && found.total, filtered, sort)}</p></div>
        <button disabled={!rows?.length} onClick={() => exportList(rows!)}><Icon name="export" />Export</button>
      </div>
      <dl className="keynumbers">{summary.keyNumbers(counts, metrics, Date.now()).map(([label, value, note, late]) => <div key={label} className={late ? 'late' : ''}><dt>{label}</dt><dd>{value}</dd><dd>{note}</dd></div>)}</dl>
      {error && <p className="error" role="alert">{error}</p>}
      <section className="box orders" aria-label="Orders">
        <div className="tabs" role="group" aria-label="Lists">{VIEWS.filter(([code]) => code !== 'tests' || (counts?.tests ?? 0) > 0).map(([code, label]) => <button key={code} aria-pressed={view === code} onClick={() => { setView(code); setRows(null) }}>{label}{code && <small>{counts?.[code]}</small>}</button>)}</div>
        <div className="strip">
          <label className="within"><Icon name="search" /><input type="search" value={words} placeholder="Search in this list" aria-label="Search in this list by order, city, brand or pincode" onChange={e => setWords(e.target.value)} /></label>
          <ListTools groups={groupsOf(found)} picked={picked} pick={next => { pick(next); setRows(null) }} sort={sort} sorts={SORTS} setSort={setSorted} total={found && found.total} noun={['order', 'orders']} />
        </div>
        {!shown.length ? <p className="empty">{rows === null ? 'Loading…' : filtered ? 'No order matches. Take one of your choices away to see more.' : view === 'desk' ? 'Well done. Nobody is waiting for you.' : 'Nothing in this list.'}</p> : <table>
          <thead><tr><th>Order</th><th>City</th><th>What they need</th><th>What they wrote</th><th>Language</th><th className="n">Value</th><th className="n">{waits ? '2-hour goal' : 'Last change'}</th><th /></tr></thead>
          <tbody>{shown.map(r => { const [label, first] = nextStep(r); return (
            <tr key={r.id} onClick={() => open(r.id)}>
              <td className="o"><a href={`/console/${r.id}`} onClick={e => { if (!e.metaKey && !e.ctrlKey) e.preventDefault() }}>{r.awb}</a><small>{r.brand}</small></td>
              <td className="c"><Town pincode={r.pincode} /><span><b>{cityName(r.city)}</b><small>{stateOf(r.pincode)}</small></span></td>
              <td className="w"><span className={`tag ${needsYou(r) ? 'open' : ''}`}>{status(r)}</span></td>
              <td className="q">{r.said ? <q>{r.said}</q> : <small>No message yet</small>}</td>
              <td className="l">{LANGUAGES[r.language]}</td>
              <td className="n v"><b>{rupees(r.cod_amount)}</b></td>
              <td className="n g">{waits ? <Goal minutes={left(r)} /> : ago(r.updated_at)}</td>
              <td className="n b"><button className={first ? 'step' : ''} aria-label={`${label}, order ${r.awb}`} onClick={e => { e.stopPropagation(); open(r.id, first) }}>{label}</button></td>
            </tr>) })}</tbody>
        </table>}
        {rows && rows.length > 0 && <p className="pages"><span>{page * PAGE + 1} to {page * PAGE + shown.length} of {(found?.total ?? rows.length).toLocaleString('en-IN')}{rows.length === 300 && '. You can turn to the first 300'}</span>
          {rows.length > PAGE && <><Turn name="previous" label="Previous page" go={page > 0 && (() => setPage(page - 1))} /><Turn name="next" label="Next page" go={(page + 1) * PAGE < rows.length && (() => setPage(page + 1))} /></>}</p>}
      </section>
    </main>
  )
}
const Turn = ({ name, label, go }: { name: 'previous' | 'next'; label: string; go?: (() => void) | false }) => <button className="turn" aria-label={label} disabled={!go} onClick={go || undefined}><Icon name={name} /></button>

/** A headline and one plain line for every reason an order can need a person. */
const HELP: Record<string, [string, string]> = {
  customer_asked: ['Customer asked to talk to a person', 'The agent stepped back at once.'],
  not_understood: ['We could not understand this customer', 'We asked again and did not guess.'],
  no_day_fits: ['No free day suits this customer', 'They asked for three days we cannot book. Please find one together.'],
  pincode: ['The pincode did not work twice', 'The address has not been changed.'],
  no_reply: ['The customer did not reply', 'We sent one message and one reminder. If they answer later, the agent carries on.'],
  book_delivery: ['A delivery still has to be booked', 'The first part is saved. The new delivery is not booked yet.'],
  write_outcome_unknown: ['The courier system did not confirm', 'We do not know yet if it was saved. We keep checking.'],
  changed_while_unknown: ['They changed their mind before the courier confirmed', 'We send nothing more, and look if their first wish was saved.'],
  already_done_differently: ['The courier system has a different booking', 'Look at the courier record before you reply.'],
  opt_out_not_saved: ['STOP is not saved in the courier system yet', 'We are silent already, and we keep trying to save it.'],
  promise_broken: ['The parcel did not come', 'We asked after the promised time, and the customer says they do not have it.'],
  visit_unclear: ['Please read the last message', 'We asked if the parcel came, and the answer was not clear.'],
  our_mistake: ['Our agent could not handle a message', 'That was our mistake, not the customer\'s. Please read the last message and answer.'],
  wish_after_stop: ['No more messages, but they still want the parcel', 'Do not write to them. Read their last message, then phone them from your calling system.'],
  no_payment_link: ['The courier system gave no payment link', 'The customer wants to pay online.'],
}
function headline(d: Detail): [string, string] {
  const booked = d.booked ? `A delivery is booked for ${booking(d.booked)}.` : 'Nothing is booked yet.'
  if (d.mode === 'human' && d.state !== 'opted_out') return ['You are handling this chat', `${d.desk_reason ? `${deskReason(d.desk_reason)}. ` : ''}${booked} The agent stays silent until you hand it back.`]
  if (d.desk_reason === 'change_after_done') return ['Customer wants to change something', `${booked} Only you can change it.`]
  if (d.state === 'done' && d.desk_reason === 'book_delivery') return [OUTCOMES[d.outcome ?? ''] ?? 'Saved', 'The new delivery still has to be booked by your team.']
  if (d.desk_reason) return HELP[d.desk_reason] ?? [deskReason(d.desk_reason), booked]
  if (d.outcome === 'by_team') return ['Finished by the team', 'If the customer writes again, the order comes back to you.']
  if (d.state === 'opted_out') return ['The customer said STOP', 'Nobody can message them again.']
  if (d.state === 'active') return ['Waiting for the customer', 'The agent is handling this chat.']
  return [OUTCOMES[d.outcome ?? 'open'] ?? 'Finished', d.booked ? booked : 'The agent has finished.']
}

function Case({ id, start, close, changed }: { id: string; start: Start; close: () => void; changed: () => void }) {
  const [data, setData] = useState<Detail | null>(null)
  const [tms, setTms] = useState<Tms | null>(null)
  const [error, setError] = useState('')
  const [side, setSide] = useState<'story' | 'courier' | 'summary'>('story')
  const [changing, setChanging] = useState(false)

  const load = useCallback(() => call<Detail>(`/conversations/${id}`).then(setData, e => setError(why(e))), [id])
  useEffect(() => {
    void load()
    const timer = setInterval(load, 4000)
    return () => clearInterval(timer)
  }, [load])
  const writes = data?.writes.length
  useEffect(() => {
    if (side !== 'story') call<Tms>(`/conversations/${id}/tms`).then(setTms, e => setError(why(e)))
  }, [id, side, writes])

  async function act(path: string, body: unknown = {}) {
    setError('')
    try { await call(`/conversations/${id}/${path}`, body); await load(); changed(); return true } catch (e) { setError(why(e)); return false }
  }
  /** The cursor goes to the reply box only after this press. Doing it whenever the box appears made the page jump down on opening. */
  async function takeOver() {
    if (await act('takeover')) setTimeout(() => document.querySelector<HTMLInputElement>('.reply input')?.focus(), 50)
  }
  /** Returns what to send instead when the text promised money, null when it was sent. */
  async function sendReply(text: string): Promise<ApiError | null> {
    try { await call(`/conversations/${id}/reply`, { text }); setError(''); return null } catch (e) {
      if (e instanceof ApiError && e.instead) return e
      setError(why(e))
      return new ApiError(0, '')
    } finally { await load(); changed() }
  }
  // Opened with the button of a row: that step starts at once. Only the first time, not whenever the data is fresh again.
  const begun = useRef(false)
  useEffect(() => {
    if (!data || begun.current) return
    begun.current = true
    if (start === 'change' && data.booked) setChanging(true)
    if (start === 'reply' && data.state !== 'opted_out') { if (data.mode === 'human') document.querySelector<HTMLInputElement>('.reply input')?.focus(); else void takeOver() }
  }, [data])
  if (!data) return <article className="case"><p className="empty">{error || 'Loading…'}</p></article>
  const human = data.mode === 'human', stopped = data.state === 'opted_out'
  const canChange = data.booked && (data.state === 'done' || ['change_after_done', 'promise_broken'].includes(data.desk_reason ?? ''))
  const [title, detail] = headline(data), answered = data.booked && data.visit && data.visit !== 'closed'
  return (
    <article className="case" aria-label={`Order ${data.awb}`}>
      <header className="box orderhead">
        <div className="recordhead"><Town pincode={data.pincode} waiting={needsYou(data)} /><div><h1>{title}</h1><p>{detail}</p></div>
          {!changing && <div className="actions">
            {canChange && <button className={needsYou(data) ? 'main' : ''} onClick={() => setChanging(true)}><Icon name="edit" />Change the delivery time</button>}
            {!stopped && !human && <button className={(needsYou(data) || silent(data)) && !canChange ? 'main' : ''} onClick={takeOver}><Icon name="send" />Reply to the customer</button>}
            {(needsYou(data) || silent(data)) && <button className={data.state === 'done' && !human ? 'main' : ''} onClick={async () => { if (await act('finish')) close() }}><Icon name="once" />Mark as finished</button>}
            {data.state === 'handed_off' && ['no_reply', 'book_delivery'].includes(data.desk_reason ?? '') && !data.called && !human && <button onClick={() => act('call')}><Icon name="phone" />Let the agent call</button>}
            {human && !stopped && <button onClick={() => act('handback')}><Icon name="back" />Hand back to the agent</button>}
          </div>}</div>
        {error && <p className="error" role="alert">{error}</p>}
        <dl className="strip5">{([['Order', data.awb], ['Brand', data.brand], ['City', `${cityName(data.city)}${stateOf(data.pincode) && stateOf(data.pincode) !== cityName(data.city) ? `, ${stateOf(data.pincode)}` : ''}`], ['To pay', `${rupees(data.cod_amount)} cash`], ['Failed because', REASONS[data.reason]], ['Phone', data.phone], ['2-hour goal', needsYou(data) || silent(data) ? <Goal minutes={left(data)} /> : 'Settled']] as [string, ReactNode][]).map(([name, value]) => <div key={name}><dt>{name}</dt><dd>{value}</dd></div>)}</dl>
      </header>
      {!answered && <Path data={data} />}
      {changing && data.booked ? <div className="box changing"><Change booked={data.booked} cancel={() => setChanging(false)} save={async body => { const ok = await act('correct', body); if (ok) setChanging(false); return ok }} /></div> : <>
        <section className="box talk" aria-label="Chat">
          <h2>Chat</h2>
          {answered && <BothSides data={data} />}
          {data.requests.length > 0 && <p className="flag calm"><Icon name="phone" /><span><b>For the rider:</b> {data.requests.map(r => REQUESTS[r]).join(', ')}.{data.booked ? ' This is in the courier’s note.' : ''}</span></p>}
          {data.nobody_came && <p className="flag"><Icon name="bell" /><span><b>The customer says nobody came.</b> The courier wrote “{REASONS[data.reason].toLowerCase()}”.{data.booked && ' The courier system has a note about it.'}</span></p>}
          <Bubbles messages={data.messages} mine="desk" />
          {human && !stopped && <Reply send={sendReply} ready={data.replies} language={LANGUAGES[data.language]} />}
        </section>
        <aside className="box about">
          <div className="tabs" role="group" aria-label="More about this order">
            {([['story', 'History'], ['courier', 'Courier'], ['summary', 'Summary']] as const).map(([code, label]) => <button key={code} aria-pressed={side === code} onClick={() => setSide(code)}>{label}</button>)}
          </div>
          {side === 'story' && <ol className="steps" tabIndex={0} aria-label="Steps">{data.steps.map((s, i) => <StepLine key={i} step={s} />)}</ol>}
          {side === 'courier' && <Courier tms={tms} data={data} />}
          {side === 'summary' && <OrderSummary data={data} tms={tms} />}
        </aside>
      </>}
    </article>
  )
}

/** Both sides next to each other: what we promised, what the customer says, and what the courier system holds. */
function BothSides({ data }: { data: Detail }) {
  const [tms, setTms] = useState<Tms | null>(null)
  useEffect(() => { call<Tms>(`/conversations/${data.id}/tms`).then(setTms, () => {}) }, [data.id, data.visit])
  const missed = data.visit === 'nobody' || data.visit === 'not_received', last = tms?.timeline.at(-1)
  return (
    <dl className="promise">
      <div><dt>We promised</dt><dd>{booking(data.booked!)}</dd></div>
      <div className={missed ? 'missed' : ''}><dt>Customer says</dt><dd>{VISITS[data.visit!]}</dd></div>
      <div><dt>Courier’s record</dt><dd>{last ? <>{plain(last.event)}<small>{time(last.at)}</small></> : '…'}</dd></div>
    </dl>
  )
}

/** Asked, said yes, saved: how far this order got, and where it is stuck. */
function Path({ data }: { data: Detail }) {
  const stuck = (needsYou(data) || silent(data)) && data.desk_reason
  const parts: [boolean, string][] = [[true, 'Asked'], [data.steps.some(s => s.kind === 'understood' && s.data.yes), 'Said yes'],
    [data.writes.some(w => w.status === 'confirmed' && w.action !== 'opt-out'), data.outcome === 'reattempt' ? 'Booked' : 'Saved']]
  const reached = parts.filter(([done]) => done).length
  const line = parts.map(([done, name]) => <li key={name} className={done ? 'done' : ''}><i>{done && <Tick />}</i>{name}</li>)
  if (stuck) line.splice(reached, 0, <li key="stuck" className="problem"><i>!</i>{silent(data) ? 'No answer' : 'Needs you'}</li>)
  return <ol className="path">{line}</ol>
}

/** The team may not read Tamil, so each ready reply says in English what it means. A tap fills the box; nothing is sent yet. */
function Reply({ send, ready, language }: { send: (text: string) => Promise<ApiError | null>; ready: TeamReply[]; language: string }) {
  const [text, setText] = useState('')
  const [stopped, setStopped] = useState<ApiError | null>(null)
  const [busy, setBusy] = useState(false)
  async function submit(e: FormEvent) {
    e.preventDefault()
    if (!text.trim() || busy) return  // a double click must not reach the customer twice
    setBusy(true)
    const problem = await send(text)
    setBusy(false)
    setStopped(problem?.instead ? problem : null)
    if (!problem) setText('')
  }
  return (
    <>
    {stopped && <div className="notsent" role="alert"><p><b>Not sent.</b> It promises money, or names an amount other than this order’s. Nobody may do that: not the agent, and not the team.</p>
      <button type="button" onClick={() => { setText(stopped.instead!); setStopped(null) }}>Say instead: “We cannot change the price”</button></div>}
    <form className="reply" onSubmit={submit}>
      <select value="" aria-label={`Ready replies in ${language}`} onChange={e => setText(ready[Number(e.target.value)].text)}><option value="" disabled>Ready replies in {language}</option>{ready.map((r, i) => <option key={r.means} value={i}>{r.means}</option>)}</select>
      <input value={text} onChange={e => setText(e.target.value)} placeholder="Write to the customer" aria-label="Your reply" maxLength={2000} />
      <button className="main" disabled={!text.trim() || busy} aria-busy={busy}>Send</button>
    </form>
    </>
  )
}

/** The courier takes bookings up to three days ahead, and never on a Sunday. */
function nextDays(): string[] {
  return [1, 2, 3].map(n => new Date(Date.now() + n * 86400000).toLocaleDateString('en-CA', { timeZone: 'Asia/Kolkata' })).filter(d => new Date(d).getUTCDay() !== 0)
}
const SLOTS = { morning: 'Morning', afternoon: 'Afternoon', evening: 'Evening' }

function Change({ booked, save, cancel }: { booked: Booking; save: (body: unknown) => Promise<boolean>; cancel: () => void }) {
  const [picked, setPicked] = useState<Booking | null>(null)
  const [reason, setReason] = useState('Customer asked for another time')
  const [busy, setBusy] = useState(false)
  const days = nextDays(), same = (a: Booking | null, date: string, slot: string) => a?.date === date && a.slot === slot
  return (
    <form onSubmit={async e => { e.preventDefault(); if (!picked) return; setBusy(true); if (!await save({ ...picked, reason })) setBusy(false) }}>
      <h2>Choose a new day and time</h2>
      <p className="lead">Booked now: {booking(booked)}</p>
      <div className="slots" style={{ gridTemplateColumns: `auto repeat(${days.length}, 1fr)` }}>
        <span />{days.map(d => <b key={d}>{day(d)}</b>)}
        {Object.entries(SLOTS).map(([slot, name]) => [<span key={slot}>{name}</span>, ...days.map(date => {
          const now = same(booked, date, slot), chosen = same(picked, date, slot)
          return <button type="button" key={date + slot} disabled={now} className={now ? 'now' : ''} aria-pressed={chosen} aria-label={`${now ? 'Now: ' : chosen ? 'New: ' : ''}${day(date)}, ${name}`} onClick={() => setPicked({ date, slot })}>{now ? 'Now' : chosen ? 'New' : ''}</button>
        })])}
      </div>
      <label>Why are you changing it?<input value={reason} onChange={e => setReason(e.target.value)} minLength={3} maxLength={200} required /></label>
      <div className="actions"><button className="main" disabled={!picked || busy}>{busy ? 'Saving…' : picked ? `Change to ${booking(picked)}` : 'Pick a time above'}</button><button type="button" onClick={cancel}>Cancel</button></div>
      <p className="small">This replaces the booking, tells the customer and stays on record. There are no Sunday deliveries.</p>
    </form>
  )
}

const plain = (code: string) => {
  if (EVENTS[code]) return EVENTS[code]
  const words = code.replaceAll('_', ' ').toLowerCase()
  return words[0].toUpperCase() + words.slice(1)
}

function Courier({ tms, data }: { tms: Tms | null; data: Detail }) {
  if (!tms) return <p className="empty">Asking the courier system…</p>
  return (
    <>
      <p className="now"><small>In the courier system now</small><strong>{tms.next_attempt ? booking(tms.next_attempt) : plain(tms.status)}</strong></p>
      <ol className="steps" tabIndex={0} aria-label="Steps">{tms.timeline.map((e, i) => <li key={i}><time>{time(e.at)}</time><span>{plain(e.event)}</span></li>)}</ol>
      {data.writes.length > 0 && <table><thead><tr><th>We asked it to</th><th>Result</th><th>Tries</th></tr></thead>
        <tbody>{data.writes.map(w => <tr key={w.key}><td>{actionName(w.action)}<small>key {w.key.slice(0, 12)}…</small></td><td>{w.status === 'confirmed' ? 'Saved' : plain(w.status)}</td><td>{w.tries}</td></tr>)}</tbody></table>}
      {data.writes.length > 0 && <p className="small">The same request always carries the same key, so the courier system can save it only once.</p>}
    </>
  )
}

/** What this brand allows (brands.toml), in one line. */
const ACTIONS = { reattempt: 'new deliveries', address_update: 'address changes', prepaid: 'online payment', rto: 'returns' }
function brandRules(rules: Rules) {
  const team = Object.entries(ACTIONS).filter(([code]) => !rules.actions.includes(code)).map(([, name]) => name)
  return `${rules.tone === 'formal' ? 'formal' : 'warm'} tone. ${team.length ? `Your team decides about ${team.join(' and ')}.` : 'The agent may settle everything.'}${rules.calls ? '' : ' No phone calls.'}`
}

function OrderSummary({ data, tms }: { data: Detail; tms: Tms | null }) {
  const [copied, setCopied] = useState(false)
  const lines = data.steps.map(s => ({ s, d: describe(s) })).filter(x => x.d && x.s.kind !== 'said')
  const correction = data.steps.find(s => s.kind === 'booking_corrected')
  const note = [
    `Shipment ${data.awb}, ${data.brand}, ${data.city}`,
    `Result: ${OUTCOMES[data.outcome ?? 'open'] ?? data.outcome}${data.booked ? `, ${booking(data.booked)}` : ''}`,
    tms ? `Courier system now: ${tms.status}${tms.next_attempt ? `, ${booking(tms.next_attempt)}` : ''}` : '',
    correction ? `Changed by the team: ${correction.data.why}` : '', '',
    'What happened:', ...lines.map(({ s, d }) => `${time(s.at)}  ${d![0]}${d![1] ? `: ${d![1]}` : ''}`),
  ].filter((l, i, all) => l || all[i - 1]).join('\n')
  return (
    <>
      <p className="small"><b>Rules of {data.brand}:</b> {brandRules(data.rules)}</p>
      <pre tabIndex={0}>{note}</pre>
      <button onClick={() => { void navigator.clipboard.writeText(note).then(() => setCopied(true)) }}>{copied && <Tick />}{copied ? 'Copied' : 'Copy summary'}</button>
    </>
  )
}
