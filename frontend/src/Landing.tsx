import { type CSSProperties, useEffect, useState } from 'react'
import { EVENTS, LANGUAGES, REASONS, call, clock, day, why } from './api'
import { ChatBox, type ChatData, Progress, useChat } from './Chat'
import { Globe } from './Globe'
import { Road } from './Road'
import { leanToMouse } from './motion'
import { Icon, type IconName, Lab, Tick, Town } from './parts'
import { savings } from './summary'

/** Tomorrow, or Monday when tomorrow is a Sunday: the same rule the agent follows. */
function nextDelivery(): string {
  const inIndia = (ahead: number) => new Date(Date.now() + ahead * 86400000).toLocaleDateString('en-CA', { timeZone: 'Asia/Kolkata' })
  const tomorrow = inIndia(1)
  return day(new Date(tomorrow).getUTCDay() === 0 ? inIndia(2) : tomorrow)
}

const FACTS: [IconName, string, string][] = [
  ['language', '4 languages', 'English, Hindi, Hinglish, Tamil'], ['once', '0 booked twice', 'in our test of 100 customers'],
  ['stop', 'Stops when asked', 'one reply, then no more messages'], ['person', 'Your team in control', 'people take the hard cases'],
]

export function Landing() {
  // A link such as /#try from another page: the browser looked for that part before it was drawn, so we go there now.
  useEffect(() => {
    const part = document.getElementById(location.hash.slice(1))
    if (part) scrollTo({ top: part.offsetTop - parseFloat(getComputedStyle(part).scrollMarginTop), behavior: 'instant' })
  }, [])
  return (
    <div className="landing">
      <Road />
      <main>
        <div className="drive">
          <div className="opening">
            <section className="hero">
              <h1>Failed delivery? <em>Fixed in one chat.</em></h1>
              <p>We message the customer, ask for a new day, and book it when they say yes.</p>
              <div className="actions"><a className="button main" href="#try">Try the chat<Icon name="goes" /></a><a className="button" href="#how">See how it works</a></div>
            </section>
            <Globe booked={nextDelivery()} />
            <Preview />
          </div>
        </div>
        <ul className="facts wrap">{FACTS.map(([icon, title, detail]) => <li key={title}><Icon name={icon} /><div><b>{title}</b><span>{detail}</span></div></li>)}</ul>
        <How />
        <Try />
        <section className="box wide" id="test">
          <h2>Does a customer ever get two vans?</h2>
          <p className="lead">When the courier system fails in the middle of a booking, simple software tries again and sends a second van. Move the slider to make it fail more often.</p>
          <Lab />
        </section>
        <section className="box wide end" id="end">
          <Savings />
          <a className="button main" href="#try">Try the chat<Icon name="goes" /></a>
        </section>
      </main>
    </div>
  )
}

/** Only the client's own numbers: returns from 31% to 24%, and 150 to 200 rupees for each return. */
function Savings() {
  const [orders, setOrders] = useState(10000)
  return (
    <>
      <h2>How much can a brand save?</h2>
      <p className="saves">{savings(orders)}</p>
      <label className="savings">For a brand with {orders.toLocaleString('en-IN')} cash orders a month
        <input type="range" min={1000} max={100000} step={1000} value={orders} style={{ '--fill': `${(orders - 1000) / 990}%` } as CSSProperties} onChange={e => setOrders(Number(e.target.value))} /></label>
      <p className="small">This is Dellivery’s goal, not our result: returns down from 31% to 24%, at ₹150 to ₹200 each.</p>
    </>
  )
}

const SAMPLES = [['Shimla', '171001', '₹1,099', 'Wants evening, not morning'], ['Sasaram', '821115', '₹1,499', 'The parcel did not come'], ['Kochi', '682001', '₹1,424', 'Pincode is wrong'], ['Bikaner', '334001', '₹974', 'Asked to talk to a person']]

/** A small picture of the orders page, with sample orders. */
function Preview() {
  return (
    <a className="preview" href="/console">
      <span className="bar"><i /><i /><i /><b>Orders that need you</b><small>Sample orders</small></span>
      <span className="halves">
        <span className="queue">{SAMPLES.map(([city, pincode, amount, why], i) => <span key={city} className={i ? '' : 'open'}><Town pincode={pincode} waiting /><b>{city}</b><em>{amount}</em><small>{why}</small></span>)}</span>
        <span className="case">
          <span className="path">{['Asked', 'Said yes', 'Booked'].map(t => <span key={t} className="done"><i><Tick /></i>{t}</span>)}<span className="problem"><i>!</i>Wants a change</span></span>
          <strong>Customer wants evening, not morning</strong>
          <span className="bubble">actually shaam ko karo</span>
          <span className="button main">Change to evening</span>
        </span>
      </span>
    </a>
  )
}

const PICTURES = {
  fail: <><path pathLength={1} className="fill" d="M14 30 42 18l28 12v30L42 72 14 60z" /><path pathLength={1} d="m14 30 28 12 28-12M42 42v30M28 24l28 12v10" /><g className="cross"><circle pathLength={1} cx="64" cy="22" r="13" /><path pathLength={1} d="m59 17 10 10m0-10L59 27" /></g></>,
  ask: <><path pathLength={1} className="fill" d="M12 18h60v38H40L26 70V56H12z" /><path pathLength={1} d="M34 31c0-10 16-10 16 0 0 7-8 6-8 12M42 49v.5" /></>,
  yes: <><path pathLength={1} className="fill" d="M72 18H12v38h32l14 14V56h14z" /><path pathLength={1} d="m31 37 8 8 15-16" /></>,
  book: <><path pathLength={1} className="fill" d="M14 20h56v50H14z" /><path pathLength={1} d="M14 34h56M28 13v13M56 13v13M31 51l8 8 15-15" /></>,
}

function How() {
  const step = (picture: keyof typeof PICTURES, title: string, detail: string) =>
    <li><svg viewBox="0 0 84 84" aria-hidden="true">{PICTURES[picture]}</svg><h3>{title}</h3><p>{detail}</p></li>
  return (
    <section className="box wide" id="how">
      <h2>How it works</h2>
      <p className="lead">A failed delivery is called an NDR, a “non-delivery report”. If nobody acts, the parcel goes back to the shop.</p>
      <ol className="how" onPointerMove={leanToMouse}>
        {step('fail', 'Delivery fails', 'The courier could not hand over the parcel.')}
        {step('ask', 'We ask the customer', 'In English, Hindi, Hinglish or Tamil.')}
        {step('yes', 'Customer says yes', 'We repeat the day and time, and wait for a yes.')}
        {step('book', 'We book it once', 'The courier gets one new delivery date.')}
      </ol>
      <p className="note"><Icon name="person" /><span><b>If we are not sure, a person takes over.</b> Your team sees the full chat and what the customer wants.</span></p>
    </section>
  )
}

/** Do not take our word for it: this is read from the courier system itself. */
function CourierRecord({ id, steps }: { id: string; steps: ChatData['steps'] }) {
  const [record, setRecord] = useState<{ awb: string; events: { at: string; event: string }[] } | null>(null)
  useEffect(() => { call<typeof record>(`/chat/${id}/courier`).then(setRecord, () => {}) }, [id])
  if (!record) return null
  const booked = record.events.filter(e => e.event === 'REATTEMPT_SCHEDULED').length
  const sent = steps.filter(s => s.kind === 'tms_write'), again = sent.filter(s => s.data.status === 'asked again').length
  // The proof, step by step: the same booking was sent several times, and the record holds one.
  if (again && booked) return (
    <div className="record proof">
      <h3>What just happened</h3>
      <ol>
        <li><b>We sent the booking.</b> No answer came back. Saved or not? We could not know.</li>
        {Array.from({ length: again }, (_, i) => <li key={i}><b>We sent it again, with the same key.</b> {i < again - 1 ? 'No answer again.' : 'This time an answer came back.'}</li>)}
        <li><b>We read the courier system’s own record: {booked === 1 ? '1 booking.' : `${booked} bookings.`}</b></li>
      </ol>
      <p>The key {String(sent[0].data.key).replace('ndr-', '')} tells the courier system that it is the same booking. Order {record.awb}.</p>
    </div>
  )
  return (
    <div className="record">
      <h3>The courier system’s own record</h3>
      <ol>{record.events.map((e, i) => <li key={i}><time>{clock(e.at)}</time>{EVENTS[e.event] ?? e.event}</li>)}</ol>
      <p><b>{booked === 1 ? '1 booking.' : booked === 0 ? 'No booking.' : `${booked} bookings.`}</b> Order {record.awb}, read just now.</p>
    </div>
  )
}

/** What happens when a customer never replies, without making anybody wait an hour and a half. */
function Silence({ live, chat }: { live: ReturnType<typeof useChat>; chat: ChatData }) {
  if (chat.state === 'done' && chat.outcome === 'reattempt' && !chat.steps.some(s => s.data.template === 'visit_question')) return (
    <p className="silence"><span><b>And after the delivery?</b>Once the promised time is over, we ask if the parcel came.</span>
      <button disabled={live.waiting !== null} onClick={() => live.post('/skip-the-wait', {})} aria-busy={live.waiting !== null}>Jump ahead</button></p>
  )
  if (chat.state !== 'active') return null
  const reminded = chat.steps.some(s => s.kind === 'said' && s.data.template === 'reminder')
  return (
    <p className="silence"><span><b>What if nobody replies?</b>{reminded ? 'One more hour of silence brings a phone call.' : 'After 30 minutes we send one reminder.'}</span>
      <button disabled={live.waiting !== null} onClick={() => live.post('/skip-the-wait', {})} aria-busy={live.waiting !== null}>Skip the wait</button></p>
  )
}

/** A live chat with the real agent, on a new test order in the courier sandbox. */
function Try() {
  const [reason, setReason] = useState('CUSTOMER_NOT_REACHABLE')
  const [language, setLanguage] = useState('hinglish')
  const [id, setId] = useState<string | null>(() => sessionStorage.getItem('demo'))  // a reload keeps the chat
  useEffect(() => { if (id) sessionStorage.setItem('demo', id); else sessionStorage.removeItem('demo') }, [id])
  const [breakIt, setBreakIt] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const live = useChat(id)

  async function start() {
    setBusy(true)
    setError('')
    try { setId((await call<{ chat: string }>('/demo/start', { reason_code: reason, language, answers_get_lost: breakIt })).chat) } catch (e) { setError(why(e)) }
    setBusy(false)
  }
  const choices = (options: Record<string, string>, value: string, choose: (code: string) => void) => (
    <div className="choices">{Object.entries(options).map(([code, name]) => <button key={code} aria-pressed={value === code} onClick={() => choose(code)}>{name}</button>)}</div>
  )
  return (
    <section className="box wide" id="try">
      <h2>Try it as a customer</h2>
      <p className="lead">This is the real agent. Choose a language, start, and reply any way you like. You can change the language at any time.</p>
      <div className="try">
        <div className="inner">
          {id && live.chat ? <ChatBox live={live} chat={live.chat} /> : (
            <div className="start">
              <fieldset><legend>Choose your language</legend>{choices(LANGUAGES, language, setLanguage)}</fieldset>
              <details><summary><span>The delivery failed because: {REASONS[reason].toLowerCase()}</span></summary><fieldset aria-label="What went wrong">{choices(REASONS, reason, setReason)}</fieldset></details>
              <label className="switch"><input type="checkbox" role="switch" checked={breakIt} onChange={e => setBreakIt(e.target.checked)} /><span><b>Break the courier system</b>It saves the booking, but its answer gets lost. Twice.</span></label>
              <button className="main" onClick={start} disabled={busy || id !== null} aria-busy={busy}>{busy || (id && !live.error) ? 'Creating a test order…' : <>Start the chat<Icon name="goes" /></>}</button>
              {(error || live.error) && <p className="error" role="alert">{error || live.error}</p>}
              <p className="small">This makes a test order. Please do not type real personal details.</p>
            </div>)}
        </div>
        <div>
          <Progress chat={live.chat} />
          {id && live.chat?.steps.some(s => s.kind === 'tms_write' && s.data.status === 'confirmed') && <CourierRecord key={live.chat.steps.length} id={id} steps={live.chat.steps} />}
          {id && live.chat && <Silence live={live} chat={live.chat} />}
          {id && <p className="after"><button onClick={() => setId(null)}>Start again</button><a href={`/chat/${id}#decisions`}>See every decision</a><a href={`/console/${id}`}>See it as the team</a></p>}
        </div>
      </div>
    </section>
  )
}
