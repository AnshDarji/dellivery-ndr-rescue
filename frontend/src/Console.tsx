import { type FormEvent, type ReactNode, useCallback, useEffect, useState } from 'react'
import { ApiError, EVENTS, LANGUAGES, OUTCOMES, REASONS, REQUESTS, VISITS, ago, call, day, deskReason, rupees, time, why } from './api'
import { Bubbles, type Message } from './Chat'
import { Header, Icon, Scene, Tick, Town, cityName } from './parts'
import { type Step, StepLine, actionName, describe } from './Steps'
import { stateOf } from './town'

interface Row {
  id: string; awb: string; brand: string; reason: string; city: string; language: string; attempt: number; cod_amount: number
  phone: string; state: string; mode: string; outcome: string | null; desk_reason: string | null; failed_at: string; updated_at: string; at_risk: number; nobody_came: boolean; called: boolean; pincode: string | null; visit: string | null; requests: string[]
}
interface Booking { date: string; slot: string }
interface TeamReply { means: string; text: string }
interface Rules { tone: string; actions: string[]; calls: boolean }
interface Detail extends Row { replies: TeamReply[]; rules: Rules; messages: Message[]; steps: Step[]; booked: Booking | null; writes: { key: string; action: string; status: string; tries: number }[] }
interface Tms { status: string; next_attempt: Booking | null; timeline: { at: string; event: string }[] }

/** Shows the page to a signed-in team member, and the sign-in form to anyone else. */
export function TeamOnly({ children }: { children: ReactNode }) {
  const [signedIn, setSignedIn] = useState<boolean | null>(null)
  const [error, setError] = useState('')
  const check = () => { call('/counts').then(() => setSignedIn(true), e => e instanceof ApiError && e.status === 401 ? setSignedIn(false) : setError(why(e))) }
  useEffect(check, [])
  return <><Scene /><Header team={signedIn === true} />{signedIn === null ? <p className="empty">{error || 'Opening…'}</p> : signedIn ? <><PauseNote />{children}</> : <SignIn done={check} />}</>
}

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
function PauseNote() {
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
  if (!asking) return <button onClick={() => setAsking(true)}>Pause the agent</button>
  return (
    <p className="askpause"><span>{error || 'Stop all messages, calls and bookings?'}</span>
      <button className="main" onClick={() => setPause(true).catch(e => setError(why(e)))}>Yes, pause</button><button onClick={() => setAsking(false)}>No</button></p>
  )
}

function SignIn({ done }: { done: () => void }) {
  const [error, setError] = useState('')
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    try { await call('/login', Object.fromEntries(new FormData(e.currentTarget))); done() } catch (problem) { setError(why(problem)) }
  }
  return (
    <main>
      <form className="box signin" onSubmit={submit}>
        <h1>Team sign in</h1>
        <p>Here the team helps customers when the agent is not sure.</p>
        <label>Name<input name="username" autoComplete="username" required autoFocus /></label>
        <label>Password<input name="password" type="password" autoComplete="current-password" required /></label>
        <button className="main">Sign in</button>
        {error && <p className="error" role="alert">{error}</p>}
        <p className="small">Just looking? <a href="/#try">Try the chat</a>, it needs no login. Judges find the login in the <a href="https://github.com/AnshDarji/dellivery-ndr-rescue#readme">project README</a>.</p>
      </form>
    </main>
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

export function Desk() {
  const [selected, setSelected] = useState<string | null>(location.pathname.split('/')[2] ?? null)
  const [view, setView] = useState<string>(selected ? '' : new URLSearchParams(location.search).get('view') ?? 'desk')
  const [filters, setFilters] = useState({ reason: '', language: '', city: new URLSearchParams(location.search).get('city') ?? '', search: '' })
  const [rows, setRows] = useState<Row[] | null>(null)
  const [counts, setCounts] = useState<Record<string, number>>({})
  const [error, setError] = useState('')

  const load = useCallback(() => {
    call<Record<string, number>>('/counts').then(setCounts, () => {})
    call<Row[]>(`/conversations?${new URLSearchParams({ state: view, ...filters })}`).then(r => { setRows(r); setError('') }, e => setError(why(e)))
  }, [view, filters])
  useEffect(() => {
    load()
    const timer = setInterval(load, 5000)
    return () => clearInterval(timer)
  }, [load])

  function open(id: string | null) {
    setSelected(id)
    history.replaceState(null, '', id ? `/console/${id}` : '/console')
    if (id && innerWidth <= 900) setTimeout(() => document.querySelector('.case')?.scrollIntoView({ behavior: 'smooth' }), 50)
  }
  // On a laptop the first order that needs you is already open.
  useEffect(() => { if (!selected && view === 'desk' && rows?.length && innerWidth > 900) open(rows[0].id) }, [rows, selected, view])

  const choose = (name: 'reason' | 'language', label: string, options: Record<string, string>) => (
    <select aria-label={label} value={filters[name]} onChange={e => setFilters({ ...filters, [name]: e.target.value })}>
      <option value="">{label}</option>{Object.entries(options).map(([code, text]) => <option key={code} value={code}>{text}</option>)}
    </select>
  )
  const n = counts.desk
  return (
    <main className="wrap">
      <div className="pagehead">
        <div>
          <h1>{n === undefined ? 'Orders' : n === 0 ? 'No orders need you' : n === 1 ? '1 order needs you' : `${n} orders need you`}</h1>
          {counts.rupees_waiting > 0 && <p className="lead">Worth {rupees(counts.rupees_waiting)}. The most urgent is on top.</p>}
        </div>
        <div className="views">{VIEWS.filter(([code]) => code !== 'tests' || counts.tests > 0).map(([code, label]) => <button key={code} aria-pressed={view === code} onClick={() => { setView(code); setRows(null); open(null) }}>{label}{code && <small>{counts[code]}</small>}</button>)}</div>
      </div>
      <div className="filters">
        <input type="search" aria-label="Find by order number, city or shop" placeholder="Order number, city or shop" value={filters.search} onChange={e => setFilters({ ...filters, search: e.target.value })} />
        {filters.city && <button className="only" onClick={() => setFilters({ ...filters, city: '' })}>Only {cityName(filters.city)} ✕</button>}{choose('reason', 'Any reason', REASONS)}{choose('language', 'Any language', LANGUAGES)}
      </div>
      {error && <p className="error" role="alert">{error}</p>}
      <div className={`desk ${selected ? 'two' : ''}`}>
        <section className="box queue" aria-label="Orders">
          {rows === null ? <p className="empty">Loading…</p> : rows.length === 0
            ? <p className="empty">{filters.search ? 'No orders match.' : view === 'desk' ? 'Nobody is waiting for you. The agent is handling every chat.' : view === 'silent' ? 'Everybody has answered so far.' : 'No orders match.'}</p>
            : <ul>{rows.map(r => (
              <li key={r.id}><button aria-pressed={r.id === selected} onClick={() => open(r.id)}>
                <Town pincode={r.pincode} waiting={needsYou(r)} /><b>{cityName(r.city)}</b><b className="amount" title="Cash on delivery">{rupees(r.cod_amount)}</b>
                <span>{status(r)}</span><small>{r.nobody_came ? 'Says nobody came' : r.brand}</small><small className="ago"><Icon name="clock" />{ago(r.updated_at)}</small>
              </button></li>))}</ul>}
        </section>
        {selected && <Case key={selected} id={selected} close={() => open(null)} changed={load} />}
      </div>
      <button className="signout" onClick={() => { void call('/logout', {}).finally(() => location.assign('/')) }}>Sign out</button>
    </main>
  )
}

/** A headline and one plain line for every reason an order can need a person. */
const HELP: Record<string, [string, string]> = {
  customer_asked: ['Customer asked to talk to a person', 'The agent stepped back at once.'],
  not_understood: ['We could not understand this customer', 'We asked again and did not guess.'],
  no_day_fits: ['No free day suits this customer', 'They asked for three days we cannot book. Please find one together.'],
  pincode: ['The pincode did not work twice', 'The address has not been changed.'],
  no_reply: ['The customer did not reply', 'We sent one message and one reminder. If they answer later, the agent carries on.'],
  book_delivery: ['A delivery still has to be booked', 'The first part is saved. The new delivery is not booked yet.'],
  write_outcome_unknown: ['The courier system did not confirm', 'We do not know yet if it was saved. We keep checking.'],
  already_done_differently: ['The courier system has a different booking', 'Look at the courier record before you reply.'],
  opt_out_not_saved: ['STOP is not saved in the courier system yet', 'We are silent already, and we keep trying to save it.'],
  promise_broken: ['The parcel did not come', 'We asked after the promised time, and the customer says they do not have it.'],
  visit_unclear: ['Please read the last message', 'We asked if the parcel came, and the answer was not clear.'],
  our_mistake: ['Our agent could not handle a message', 'That was our mistake, not the customer\'s. Please read the last message and answer.'],
  wish_after_stop: ['No more messages, but they still want the parcel', 'Do not write to them. Read their last message, then phone them.'],
  no_payment_link: ['The courier system gave no payment link', 'The customer wants to pay online.'],
}
function headline(d: Detail): [string, string] {
  const booked = d.booked ? `A delivery is booked for ${booking(d.booked)}.` : 'Nothing is booked yet.'
  if (d.desk_reason === 'change_after_done') return ['Customer wants to change something', `${booked} Only you can change it.`]
  if (d.state === 'done' && d.desk_reason === 'book_delivery') return [OUTCOMES[d.outcome ?? ''] ?? 'Saved', 'The new delivery still has to be booked by your team.']
  if (d.desk_reason) return HELP[d.desk_reason] ?? [deskReason(d.desk_reason), booked]
  if (d.outcome === 'by_team') return ['Finished by the team', 'If the customer writes again, the order comes back to you.']
  if (d.mode === 'human') return ['You are talking to this customer', `The agent stays silent. ${booked}`]
  if (d.state === 'opted_out') return ['The customer said STOP', 'Nobody can message them again.']
  if (d.state === 'active') return ['Waiting for the customer', 'The agent is handling this chat.']
  return [OUTCOMES[d.outcome ?? 'open'] ?? 'Finished', d.booked ? booked : 'The agent has finished.']
}

function Case({ id, close, changed }: { id: string; close: () => void; changed: () => void }) {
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
  if (!data) return <article className="box case"><p className="empty">{error || 'Loading…'}</p></article>
  const human = data.mode === 'human', stopped = data.state === 'opted_out'
  const canChange = data.booked && (data.state === 'done' || ['change_after_done', 'promise_broken'].includes(data.desk_reason ?? ''))
  const [title, detail] = headline(data), answered = data.booked && data.visit && data.visit !== 'closed'
  return (
    <article className="box case" aria-label={`Order ${data.awb}`}>
      <button className="back" onClick={close}>‹ All orders</button>
      <p className="meta small"><span>{data.brand}, {cityName(data.city)}{stateOf(data.pincode) && stateOf(data.pincode) !== cityName(data.city) ? `, ${stateOf(data.pincode)}` : ''}</span><span>Order {data.awb}</span><span>{rupees(data.cod_amount)} cash on delivery</span><span>Phone {data.phone}</span></p>
      {changing && data.booked ? <Change booked={data.booked} cancel={() => setChanging(false)} save={async body => { const ok = await act('correct', body); if (ok) setChanging(false); return ok }} />
        : <>
          {!answered && <Path data={data} />}
          <h2>{title}</h2>
          <p className="lead">{detail}</p>
          {answered && <BothSides data={data} />}
          {data.requests.length > 0 && <p className="flag calm"><Icon name="phone" /><span><b>For the rider:</b> {data.requests.map(r => REQUESTS[r]).join(', ')}.{data.booked ? ' This is in the courier’s note.' : ''}</span></p>}
          {data.nobody_came && <p className="flag"><Icon name="bell" /><span><b>The customer says nobody came.</b> The courier wrote “{REASONS[data.reason].toLowerCase()}”.{data.booked && ' The courier system has a note about it.'}</span></p>}
          <div className="actions">
            {canChange && <button className={needsYou(data) ? 'main' : ''} onClick={() => setChanging(true)}><Icon name="edit" />Change the delivery time</button>}
            {!stopped && !human && <button className={(needsYou(data) || silent(data)) && !canChange ? 'main' : ''} onClick={takeOver}><Icon name="send" />Reply to the customer</button>}
            {(needsYou(data) || silent(data)) && <button className={data.state === 'done' && !human ? 'main' : ''} onClick={async () => { if (await act('finish')) close() }}><Icon name="once" />Mark as finished</button>}
            {data.state === 'handed_off' && ['no_reply', 'book_delivery'].includes(data.desk_reason ?? '') && !data.called && !human && <button onClick={() => act('call')}><Icon name="phone" />Let the agent call</button>}
            {human && !stopped && <button onClick={() => act('handback')}>Hand back to the agent</button>}
          </div>
        </>}
      {error && <p className="error" role="alert">{error}</p>}
      <div className="halves">
        <div>
          <h3>Chat</h3>
          <Bubbles messages={data.messages} mine="desk" />
          {human && !stopped && <Reply send={sendReply} ready={data.replies} language={LANGUAGES[data.language]} />}
        </div>
        <div>
          <div className="views" role="group" aria-label="More about this order">
            {([['story', 'History'], ['courier', 'Courier'], ['summary', 'Summary']] as const).map(([code, label]) => <button key={code} aria-pressed={side === code} onClick={() => setSide(code)}>{label}</button>)}
          </div>
          {side === 'story' && <ol className="steps" tabIndex={0} aria-label="Steps">{data.steps.map((s, i) => <StepLine key={i} step={s} />)}</ol>}
          {side === 'courier' && <Courier tms={tms} data={data} />}
          {side === 'summary' && <Summary data={data} tms={tms} />}
        </div>
      </div>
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
  async function submit(e: FormEvent) {
    e.preventDefault()
    if (!text.trim()) return
    const problem = await send(text)
    setStopped(problem?.instead ? problem : null)
    if (!problem) setText('')
  }
  return (
    <>
    {stopped && <div className="notsent" role="alert"><p><b>Not sent.</b> It promises money, or names an amount other than this order’s. Nobody may do that: not the agent, and not the team.</p>
      <button type="button" onClick={() => { setText(stopped.instead!); setStopped(null) }}>Say instead: “We cannot change the price”</button></div>}
    <p className="small ready">Ready replies in {language}</p>
    <div className="quick">{ready.map(r => <button key={r.means} type="button" onClick={() => setText(r.text)}>{r.means}</button>)}</div>
    <form className="reply" onSubmit={submit}>
      <input value={text} onChange={e => setText(e.target.value)} placeholder="Write to the customer" aria-label="Your reply" />
      <button className="main" disabled={!text.trim()}>Send</button>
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

function Summary({ data, tms }: { data: Detail; tms: Tms | null }) {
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
      <button onClick={() => { void navigator.clipboard.writeText(note).then(() => setCopied(true)) }}>{copied ? 'Copied' : 'Copy summary'}</button>
    </>
  )
}
