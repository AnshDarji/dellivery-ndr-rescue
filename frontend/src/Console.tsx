import { type FormEvent, useCallback, useEffect, useState } from 'react'
import { ApiError, LANGUAGES, OUTCOMES, REASONS, call, clock, deskReason, rupees, time, why } from './api'
import { Bubbles, type Message } from './Chat'
import { Header } from './Landing'

interface Row {
  id: string; awb: string; brand: string; reason: string; city: string; language: string; attempt: number; cod_amount: number
  phone: string; channel: string; state: string; mode: string; outcome: string | null; desk_reason: string | null
  failed_at: string; updated_at: string; at_risk: number
}
interface Step { at: string; kind: string; data: Record<string, any> }
interface Detail extends Row {
  messages: Message[]; steps: Step[]; booked: { date: string; slot: string } | null
  writes: { key: string; action: string; status: string; tries: number }[]
}
interface Tms { status: string; payment_mode: string; next_attempt: { date: string; slot: string } | null; opted_out: boolean; timeline: { at: string; event: string }[] }

export function Console() {
  const [signedIn, setSignedIn] = useState<boolean | null>(null)
  const check = () => { call('/metrics').then(() => setSignedIn(true), e => setSignedIn(e instanceof ApiError && e.status === 401 ? false : null)) }
  useEffect(check, [])
  return (
    <>
      <Header />
      {signedIn === null ? <p className="empty">Opening the console…</p> : signedIn ? <Desk /> : <SignIn done={check} />}
    </>
  )
}

function SignIn({ done }: { done: () => void }) {
  const [error, setError] = useState('')
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    const form = new FormData(e.currentTarget)
    try {
      await call('/login', { username: form.get('username'), password: form.get('password') })
      done()
    } catch (problem) { setError(why(problem)) }
  }
  return (
    <main className="signin">
      <form className="slip" onSubmit={submit}>
        <h1>Sign in to the desk</h1>
        <label>Name<input name="username" autoComplete="username" required autoFocus /></label>
        <label>Password<input name="password" type="password" autoComplete="current-password" required /></label>
        <button className="primary">Sign in</button>
        {error && <p className="error" role="alert">{error}</p>}
        <p className="note">The test login is in the project README.</p>
      </form>
    </main>
  )
}

const VIEWS = [['desk', 'Needs a person'], ['', 'All chats'], ['active', 'In progress'], ['done', 'Done']] as const

function Desk() {
  const [selected, setSelected] = useState<string | null>(location.pathname.split('/')[2] ?? null)
  const [tab, setTab] = useState<'chats' | 'numbers'>('chats')
  const [view, setView] = useState<string>(selected ? '' : 'desk')
  const [filters, setFilters] = useState({ reason: '', language: '', search: '' })
  const [rows, setRows] = useState<Row[] | null>(null)
  const [error, setError] = useState('')

  const load = useCallback(() => {
    call<Row[]>(`/conversations?${new URLSearchParams({ state: view, ...filters })}`)
      .then(r => { setRows(r); setError('') }, e => setError(why(e)))
  }, [view, filters])
  useEffect(() => {
    load()
    const timer = setInterval(load, 5000)
    return () => clearInterval(timer)
  }, [load])

  function open(id: string | null) {
    setSelected(id)
    history.replaceState(null, '', id ? `/console/${id}` : '/console')
  }
  const select = (name: 'reason' | 'language', label: string, options: Record<string, string>) => (
    <select aria-label={label} value={filters[name]} onChange={e => setFilters({ ...filters, [name]: e.target.value })}>
      <option value="">{label}</option>
      {Object.entries(options).map(([code, text]) => <option key={code} value={code}>{text}</option>)}
    </select>
  )

  return (
    <main className="desk">
      <div className="tabs" role="tablist">
        <button role="tab" aria-selected={tab === 'chats'} onClick={() => setTab('chats')}>Chats</button>
        <button role="tab" aria-selected={tab === 'numbers'} onClick={() => setTab('numbers')}>Numbers</button>
      </div>
      {tab === 'numbers' ? <Numbers /> : (
        <div className={`split ${selected ? 'open' : ''}`}>
          <section className="list" aria-label="Chats">
            <div className="views">
              {VIEWS.map(([code, label]) => <button key={code} aria-pressed={view === code} onClick={() => { setView(code); setRows(null) }}>{label}</button>)}
            </div>
            <div className="filters">
              {select('reason', 'Any reason', REASONS)}
              {select('language', 'Any language', LANGUAGES)}
              <input aria-label="Find by AWB" placeholder="AWB" value={filters.search} onChange={e => setFilters({ ...filters, search: e.target.value })} />
            </div>
            {error && <p className="error" role="alert">{error}</p>}
            {rows === null ? <p className="empty">Loading…</p> : rows.length === 0
              ? <p className="empty">{view === 'desk' ? 'Nobody is waiting for the desk.' : 'No chats match.'}</p>
              : <ul>{rows.map(r => (
                <li key={r.id}>
                  <button className="row" aria-current={r.id === selected} onClick={() => open(r.id)}>
                    <span className="line"><strong>{r.awb}</strong>{(r.state === 'active' || r.state === 'handed_off') && <span className="money" title="Order value plus return freight, 1.5 times on a second failed attempt">{rupees(r.at_risk)} at risk</span>}</span>
                    <span className="line"><span>{r.brand}, {r.city}</span><Status row={r} /></span>
                    <span className="small">{REASONS[r.reason]} · attempt {r.attempt} · {LANGUAGES[r.language]}</span>
                    {r.desk_reason && <span className="need">{deskReason(r.desk_reason)}</span>}
                  </button>
                </li>))}</ul>}
          </section>
          {selected ? <Conversation key={selected} id={selected} close={() => open(null)} changed={load} />
            : <section className="detail"><p className="empty">Choose a chat to see what happened and why.</p></section>}
        </div>
      )}
    </main>
  )
}

function Status({ row }: { row: Row }) {
  if (row.mode === 'human') return <span className="status person">With a person</span>
  if (row.state === 'handed_off') return <span className="status waiting">Waiting for desk</span>
  if (row.state === 'active') return <span className="status">In progress</span>
  return <span className="status done">{OUTCOMES[row.outcome ?? 'open'] ?? row.outcome}</span>
}

function Conversation({ id, close, changed }: { id: string; close: () => void; changed: () => void }) {
  const [data, setData] = useState<Detail | null>(null)
  const [tms, setTms] = useState<Tms | null>(null)
  const [error, setError] = useState('')
  const [text, setText] = useState('')
  const [side, setSide] = useState<'why' | 'tms' | 'note'>('why')

  const load = useCallback(() => call<Detail>(`/conversations/${id}`).then(setData, e => setError(why(e))), [id])
  useEffect(() => {
    void load()
    const timer = setInterval(load, 4000)
    return () => clearInterval(timer)
  }, [load])
  const writes = data?.writes.length
  useEffect(() => {
    if (side !== 'why') call<Tms>(`/conversations/${id}/tms`).then(setTms, e => setError(why(e)))
  }, [id, side, writes])

  async function act(path: string, body: unknown = {}) {
    setError('')
    try { await call(`/conversations/${id}/${path}`, body); await load(); changed(); return true } catch (e) { setError(why(e)); return false }
  }
  if (!data) return <section className="detail"><p className="empty">{error || 'Loading…'}</p></section>
  const human = data.mode === 'human', stopped = data.state === 'opted_out'
  return (
    <section className="detail" aria-label={`Chat ${data.awb}`}>
      <header>
        <button className="back" onClick={close}>‹ All chats</button>
        <div>
          <h2>{data.awb}</h2>
          <p className="small">{data.brand}, {data.city} · {rupees(data.cod_amount)} cash on delivery · phone {data.phone} · failed {time(data.failed_at)}</p>
        </div>
        {!stopped && <button className={human ? '' : 'primary'} onClick={() => act(human ? 'handback' : 'takeover')}>{human ? 'Hand back to agent' : 'Take over'}</button>}
      </header>
      {error && <p className="error" role="alert">{error}</p>}
      <div className="panes">
        <div className="talk">
          <Bubbles messages={data.messages} mine="desk" />
          {stopped ? <p className="typing">The customer said STOP. Nobody can message them.</p> : human ? (
            <form onSubmit={async e => { e.preventDefault(); if (text.trim() && await act('reply', { text })) setText('') }}>
              <input value={text} onChange={e => setText(e.target.value)} placeholder="Write to the customer" aria-label="Your reply" />
              <button className="primary" disabled={!text.trim()}>Send</button>
            </form>) : <p className="typing">{data.state === 'active' ? 'The agent is answering.' : data.state === 'handed_off' ? 'The agent is waiting for you.' : 'The agent has finished.'} Take over to write yourself.</p>}
        </div>
        <div className="side">
          <div className="views">
            <button aria-pressed={side === 'why'} onClick={() => setSide('why')}>What happened</button>
            <button aria-pressed={side === 'tms'} onClick={() => setSide('tms')}>In the TMS</button>
            <button aria-pressed={side === 'note'} onClick={() => setSide('note')}>Incident note</button>
          </div>
          {side === 'why' && <ol className="steps">{data.steps.map((s, i) => <StepLine key={i} step={s} />)}</ol>}
          {side === 'tms' && <TmsView tms={tms} data={data} />}
          {side === 'note' && <Note data={data} tms={tms} />}
          {data.booked && data.state === 'done' && side !== 'note' && <Correct booked={data.booked} save={body => act('correct', body)} />}
        </div>
      </div>
    </section>
  )
}

const ACTIONS: Record<string, string> = {
  reattempt: 'Book delivery', address: 'Save address', 'payment-mode': 'Switch to online payment', rto: 'Return order', 'opt-out': 'Save STOP',
}
const actionName = (a: string) => ACTIONS[a.split('#')[0]] + (a.includes('#') ? ' (desk correction)' : '')
const MEANING: Record<string, string> = {
  reattempt: 'wants a delivery', address_update: 'address details', prepaid: 'wants to pay online', rto: 'wants to return it',
  opt_out: 'STOP', abuse: 'angry', price: 'asks for money off', human: 'wants a person',
}

function describe({ kind, data }: Step): [string, string?] | null {
  switch (kind) {
    case 'delivery_failed': return ['Delivery failed', `${REASONS[data.reason]}, attempt ${data.attempt}`]
    case 'understood': {
      const parts = [data.yes ? 'a clear yes' : data.no && !data.intent ? 'a no' : data.intent ? MEANING[data.intent] : 'not clear, so we ask', data.day, data.slot]
      return [`Understood by ${data.by === 'llm' ? 'the AI' : 'our rules'}`, parts.filter(Boolean).join(', ')]
    }
    case 'asked_ai': return ['The AI saw only this', `“${data.saw}”`]
    case 'said': return ['Replied', `template “${data.template.replaceAll('_', ' ')}”`]
    case 'tms_write': return data.status === 'sending' ? null
      : [`${actionName(data.action)}: ${data.status}`, `key ${data.key}…${data.code ? `, ${data.code}` : ''}`]
    case 'handed_to_desk': return ['Passed to the desk', deskReason(data.reason)]
    case 'taken_over': return ['A person took over']
    case 'handed_back': return ['Handed back to the agent']
    case 'desk_replied': return ['The desk wrote to the customer']
    case 'booking_corrected': return ['The desk corrected the booking', `${data.old_day} ${data.old_slot} → ${data.day} ${data.slot}. ${data.why}`]
    default: return [kind]
  }
}

function StepLine({ step }: { step: Step }) {
  const line = describe(step)
  if (!line) return null
  return <li className={step.kind}><time>{clock(step.at)}</time><span><strong>{line[0]}</strong>{line[1] && <span className="small">{line[1]}</span>}</span></li>
}

function TmsView({ tms, data }: { tms: Tms | null; data: Detail }) {
  if (!tms) return <p className="empty">Asking the TMS…</p>
  return (
    <>
      <p><strong>{tms.status.replaceAll('_', ' ').toLowerCase()}</strong>{tms.next_attempt && ` for ${tms.next_attempt.date}, ${tms.next_attempt.slot}`}</p>
      <ol className="steps">{tms.timeline.map((e, i) => <li key={i}><time>{time(e.at)}</time><span><strong>{e.event.replaceAll('_', ' ').toLowerCase()}</strong></span></li>)}</ol>
      {data.writes.length > 0 && <table><thead><tr><th>Our request</th><th>Result</th><th>Rounds</th></tr></thead>
        <tbody>{data.writes.map(w => <tr key={w.key}><td>{actionName(w.action)}</td><td>{w.status}</td><td>{w.tries}</td></tr>)}</tbody></table>}
    </>
  )
}

function Correct({ booked, save }: { booked: { date: string; slot: string }; save: (body: unknown) => Promise<boolean> }) {
  const [open, setOpen] = useState(false)
  if (!open) return <button onClick={() => setOpen(true)}>Correct this booking</button>
  return (
    <form className="correct" onSubmit={async e => {
      e.preventDefault()
      const form = new FormData(e.currentTarget)
      if (await save(Object.fromEntries(form))) setOpen(false)
    }}>
      <p className="small">This replaces the booking in the TMS, tells the customer, and is kept on record.</p>
      <label>Date<input type="date" name="date" defaultValue={booked.date} required /></label>
      <label>Time<select name="slot" defaultValue={booked.slot}><option value="morning">Morning</option><option value="afternoon">Afternoon</option><option value="evening">Evening</option></select></label>
      <label>What was wrong?<input name="reason" minLength={3} maxLength={200} required /></label>
      <button className="primary">Replace booking</button>
    </form>
  )
}

function Note({ data, tms }: { data: Detail; tms: Tms | null }) {
  const lines = data.steps.map(s => ({ s, d: describe(s) })).filter(x => x.d && x.s.kind !== 'said')
  const correction = data.steps.find(s => s.kind === 'booking_corrected')
  const note = [
    `Shipment ${data.awb}, ${data.brand}, ${data.city}`,
    `Result: ${OUTCOMES[data.outcome ?? 'open'] ?? data.outcome}${data.booked ? `, ${data.booked.date} ${data.booked.slot}` : ''}`,
    tms ? `TMS now: ${tms.status}${tms.next_attempt ? `, ${tms.next_attempt.date} ${tms.next_attempt.slot}` : ''}` : '',
    correction ? `Corrected by the desk: ${correction.data.why}` : '', '',
    'What happened:', ...lines.map(({ s, d }) => `${time(s.at)}  ${d![0]}${d![1] ? `: ${d![1]}` : ''}`),
  ].filter((l, i, all) => l || all[i - 1]).join('\n')
  const [copied, setCopied] = useState(false)
  return (
    <>
      <pre className="incident">{note}</pre>
      <button onClick={() => { void navigator.clipboard.writeText(note).then(() => setCopied(true)) }}>{copied ? 'Copied' : 'Copy note'}</button>
    </>
  )
}

interface Group { name: string; chats: number; rescued: number }
interface NumbersData {
  contacted: number; contacted_within_30_min: number; resolved: number; rescued: number; rescued_percent: number | null
  minutes_to_resolve_median: number | null; minutes_to_resolve_p90: number | null; opted_out: number; with_desk: number
  double_bookings: number; llm_calls: number; llm_rupees: number; rupees_per_rescue: number | null; return_cost_avoided_at_most: number
  groups: Record<string, number>; by_reason: Group[]; by_language: Group[]
}

function Numbers() {
  const [n, setN] = useState<NumbersData | null>(null)
  const [error, setError] = useState('')
  useEffect(() => { call<NumbersData>('/metrics').then(setN, e => setError(why(e))) }, [])
  if (!n) return <p className="empty">{error || 'Counting…'}</p>
  const minutes = (m: number | null) => m === null ? 'none yet' : m < 90 ? `${Math.round(m)} min` : `${(m / 60).toFixed(1)} h`
  const table = (title: string, groups: Group[], names: Record<string, string>) => (
    <section><h3>{title}</h3><table><thead><tr><th></th><th>Chats</th><th>Rescued</th></tr></thead>
      <tbody>{groups.map(g => <tr key={g.name}><td>{names[g.name] ?? g.name}</td><td>{g.chats}</td><td>{g.rescued} ({Math.round(100 * g.rescued / g.chats)}%)</td></tr>)}</tbody></table></section>
  )
  return (
    <div className="numbers">
      <p className="headline"><strong>{n.rescued}</strong> of {n.contacted} failed deliveries rescued{n.rescued_percent !== null && ` (${n.rescued_percent}%)`}</p>
      <dl>
        <div><dt>Contacted</dt><dd>{n.contacted}</dd></div>
        <div><dt>Contacted within 30 minutes</dt><dd>{n.contacted_within_30_min}</dd></div>
        <div><dt>Resolved</dt><dd>{n.resolved}</dd></div>
        <div><dt>Time to resolve, typical</dt><dd>{minutes(n.minutes_to_resolve_median)}</dd></div>
        <div><dt>Time to resolve, slowest 10%</dt><dd>{minutes(n.minutes_to_resolve_p90)}</dd></div>
        <div><dt>With the desk</dt><dd>{n.with_desk}</dd></div>
        <div><dt>Said STOP</dt><dd>{n.opted_out}</dd></div>
        <div><dt>Double bookings</dt><dd>{n.double_bookings}</dd></div>
        <div><dt>AI cost per rescue (limit ₹10)</dt><dd>{n.rupees_per_rescue === null ? 'none yet' : rupees(n.rupees_per_rescue)}</dd></div>
        <div><dt>Return cost avoided, at most</dt><dd>{rupees(n.return_cost_avoided_at_most)}</dd></div>
      </dl>
      <div className="tables">
        {table('By reason', n.by_reason, REASONS)}
        {table('By language', n.by_language, LANGUAGES)}
      </div>
      <p className="note">Rescued means the customer agreed to a new delivery, a fixed address or online payment. The TMS does not tell us whether the parcel then arrived, so the avoided cost is an upper limit.
        {' '}{n.groups.holdout ? `${n.groups.holdout} new deliveries stay with the desk as a comparison group.` : 'From the live feed, one in five new deliveries stays with the desk as a comparison group.'}</p>
    </div>
  )
}
