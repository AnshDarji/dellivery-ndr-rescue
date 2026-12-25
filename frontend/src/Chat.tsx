import { type ReactNode, useCallback, useEffect, useRef, useState } from 'react'
import { LANGUAGES, OUTCOMES, REASONS, call, clock, day, stamp, why } from './api'
import { Phone } from './Phone'
import { van } from './art'
import { Icon, Tick } from './parts'
import { type Step, StepLine, describe } from './Steps'
import { skyOf, skyline } from './town'

export interface Message { id: number; from: 'customer' | 'agent' | 'ops'; text: string; at: string }
export interface ChatData {
  brand: string; city: string; pincode: string | null; state: string; pending: boolean; expecting: string | null; language: string; with_person: boolean; paused: boolean
  outcome: string | null; day: string | null; slot: string | null; messages: Message[]; steps: Step[]
  languages: string[]; choices: string[]; wants_place: boolean; call: 'ringing' | 'answered' | 'declined' | 'missed' | null; keys: PhoneKey[]
}
export interface PhoneKey { key: string; say: string; sends: string }

/** The page around the chat, in the customer's own language. What the agent says comes from the server. */
export const WORDS: Record<string, {
  speak: string; type: string; send: string; stop: string; booked: string; locale: string; times: Record<string, string>; place: string; findingPlace: string
  calling: string; answer: string; decline: string; again: string; hangUp: string; ended: string; noVoice: string; youStopped: string
}> = {
  en: { speak: 'Language', type: 'Type a message', send: 'Send', stop: 'Stop messages', booked: 'Booked', locale: 'en-IN', times: { morning: 'morning', afternoon: 'afternoon', evening: 'evening' }, place: 'Share my location', findingPlace: 'Finding your place…',
    calling: 'is calling', answer: 'Answer', decline: 'Decline', again: 'Say it again', hangUp: 'Hang up', ended: 'Call ended', noVoice: 'This device has no voice for this language, so please read along.', youStopped: 'You said STOP. We will not message you again.' },
  hinglish: { speak: 'Bhasha', type: 'Message likhein', send: 'Bhejein', stop: 'Message band karein', booked: 'Book ho gaya', locale: 'en-IN', times: { morning: 'subah', afternoon: 'dopahar', evening: 'shaam' }, place: 'Meri location bhejein', findingPlace: 'Jagah dhoondh rahe hain…',
    calling: 'ka call aa raha hai', answer: 'Uthayein', decline: 'Kaat dein', again: 'Phir se sunein', hangUp: 'Call khatam karein', ended: 'Call khatam', noVoice: 'Is phone mein is bhasha ki awaaz nahi hai, please padh lein.', youStopped: 'Aapne STOP likha. Ab hum aapko message nahi karenge.' },
  hi: { speak: 'भाषा', type: 'मैसेज लिखें', send: 'भेजें', stop: 'मैसेज बंद करें', booked: 'बुक हो गया', locale: 'hi-IN', times: { morning: 'सुबह', afternoon: 'दोपहर', evening: 'शाम' }, place: 'मेरी लोकेशन भेजें', findingPlace: 'जगह ढूँढ रहे हैं…',
    calling: 'का कॉल आ रहा है', answer: 'उठाएँ', decline: 'काट दें', again: 'फिर से सुनें', hangUp: 'कॉल खत्म करें', ended: 'कॉल खत्म', noVoice: 'इस फ़ोन में इस भाषा की आवाज़ नहीं है, कृपया पढ़ लें।', youStopped: 'आपने STOP लिखा है। अब हम आपको मैसेज नहीं करेंगे।' },
  ta: { speak: 'மொழி', type: 'மெசேஜ் எழுதுங்கள்', send: 'அனுப்பு', stop: 'செய்திகளை நிறுத்து', booked: 'பதிவாகியுள்ளது', locale: 'ta-IN', times: { morning: 'காலை', afternoon: 'மதியம்', evening: 'மாலை' }, place: 'என் இருப்பிடத்தை அனுப்பு', findingPlace: 'இடத்தைத் தேடுகிறோம்…',
    calling: 'அழைக்கிறது', answer: 'எடு', decline: 'துண்டி', again: 'மீண்டும் சொல்லுங்கள்', hangUp: 'அழைப்பை முடி', ended: 'அழைப்பு முடிந்தது', noVoice: 'இந்தக் கருவியில் இந்த மொழிக்கான குரல் இல்லை, தயவுசெய்து படியுங்கள்.', youStopped: 'நீங்கள் STOP என்று அனுப்பியுள்ளீர்கள். இனி உங்களுக்கு செய்தி வராது.' },
}

export function Bubbles({ messages, mine, working }: { messages: Message[]; mine: 'customer' | 'desk'; working?: boolean }) {
  const list = useRef<HTMLDivElement>(null)
  useEffect(() => {
    const toEnd = () => list.current?.scrollTo({ top: list.current.scrollHeight })
    toEnd()
    void document.fonts.ready.then(toEnd)  // the letters change height once our fonts arrive
  }, [messages.length, working])
  return (
    <div className="bubbles" role="log" aria-live="polite" aria-label="Messages" tabIndex={0} ref={list}>
      {messages.map(m => (
        <div key={m.id} className={`bubble ${(m.from === 'customer') === (mine === 'customer') ? 'mine' : 'theirs'} ${m.from}`}>
          {m.from === 'ops' && <b>Dellivery team</b>}
          <Linked text={m.text} />
          <time>{stamp(m.at)}</time>
        </div>
      ))}
      {working && <div className="bubble theirs dots" role="status" aria-label="Working on it"><i /><i /><i /></div>}
    </div>
  )
}

function Linked({ text }: { text: string }) {
  return <p>{text.split(/(https?:\/\/\S+)/).map((part, i) =>
    i % 2 ? <a key={i} href={part} target="_blank" rel="noreferrer">{part}</a> : part)}</p>
}

/** One live chat with the real agent: loads it, keeps it fresh and sends messages. */
export function useChat(id: string | null) {
  const [chat, setChat] = useState<ChatData | null>(null)
  const [waiting, setWaiting] = useState<string | null>(null)
  const [error, setError] = useState('')
  const current = useRef(id)  // an answer that arrives after "Start again" belongs to the old chat
  const load = useCallback(() => call<ChatData>(`/chat/${id}`).then(c => { if (current.current === id) setChat(c) }), [id])
  useEffect(() => {
    setChat(null)
    setError('')
    setWaiting(null)
    current.current = id
    if (!id) return
    load().catch(e => setError(why(e)))
    const timer = setInterval(() => { load().catch(() => {}) }, 4000)
    return () => clearInterval(timer)
  }, [id, load])

  const send = (text: string) => post('', { text, client_id: crypto.randomUUID?.() ?? `${Date.now()}-${Math.random()}` }, text)
  async function post(path: string, body: unknown, shown: string | null = null): Promise<boolean> {
    setError('')
    setWaiting(shown)
    try {
      await call(`/chat/${id}${path}`, body)
      await load()
      return true
    } catch (e) {
      if (current.current === id) setError(why(e))
      return false
    } finally { if (current.current === id) setWaiting(null) }
  }
  return { chat, waiting, error, send, post, setError }
}

export function ChatBox({ live, chat }: { live: ReturnType<typeof useChat>; chat: ChatData }) {
  const { waiting, error, send, post, setError } = live
  const [text, setText] = useState('')
  const [locating, setLocating] = useState(false)
  const words = WORDS[chat.language] ?? WORDS.en
  const booked = chat.state === 'done' && chat.outcome === 'reattempt' && chat.day && chat.slot
  const saved = chat.messages.findLast(m => m.from === 'customer')?.text === waiting  // a refresh may bring it back before the reply
  const shown = waiting && !saved ? [...chat.messages, { id: -1, from: 'customer' as const, text: waiting, at: new Date().toISOString() }] : chat.messages
  async function submit(value: string) {
    const message = value.trim()
    if (!message || waiting) return
    setText('')
    if (!await send(message)) setText(message)
  }
  /** The phone finds the place itself. A guess that is a kilometre off would only mislead the courier, so we refuse it. */
  function sharePlace() {
    setError('')
    setLocating(true)
    navigator.geolocation.getCurrentPosition(async ({ coords }) => {
      if (coords.accuracy > 100) setError('This device does not know its exact place. Please type a landmark instead.')
      else await post('/place', { lat: coords.latitude, lon: coords.longitude }, words.place)
      setLocating(false)
    }, () => { setError('We could not get your location. Please type a landmark instead.'); setLocating(false) }, { enableHighAccuracy: true, timeout: 15000 })
  }
  return (
    <div className="chatbox">
      <Phone live={live} chat={chat} />
      {chat.languages.length > 1 && <label className="speaks"><Icon name="language" />{words.speak}
        <select value={chat.language} disabled={waiting !== null} onChange={e => void post('/language', { language: e.target.value })}>{chat.languages.map(l => <option key={l} value={l}>{LANGUAGES[l]}</option>)}</select></label>}
      <Bubbles messages={shown} mine="customer" working={waiting !== null} />
      {booked && <p className="booked"><Tick />{words.booked}: {day(chat.day!, words.locale)}, {words.times[booked]}<svg viewBox="-86 -46 128 48" aria-hidden="true" dangerouslySetInnerHTML={{ __html: van }} /></p>}
      {chat.state === 'opted_out' && <p className="small">{words.youStopped}</p>}
      {error && <p className="error" role="alert">{error}</p>}
      {!waiting && (chat.choices.length > 0 || chat.wants_place) && (
        <div className="quick">
          {chat.wants_place && 'geolocation' in navigator && <button onClick={sharePlace} disabled={locating}><Icon name="pin" />{locating ? words.findingPlace : words.place}</button>}
          {chat.choices.map(o => <button key={o} onClick={() => submit(o)}>{o}</button>)}
        </div>)}
      <form onSubmit={e => { e.preventDefault(); void submit(text) }}>
        <input value={text} onChange={e => setText(e.target.value)} placeholder={words.type} aria-label="Your message" maxLength={2000} />
        <button className="main" disabled={!text.trim() || waiting !== null} aria-busy={waiting !== null}>{words.send}</button>
      </form>
      {/* Small and apart on purpose: one tap ends the chat for good. */}
      {chat.state !== 'opted_out' && <button className="link careful stop" onClick={() => submit('STOP')}>{words.stop} (STOP)</button>}
    </div>
  )
}

const capital = (text: string) => text.charAt(0).toUpperCase() + text.slice(1)

type Stage = ['done' | 'problem' | 'next', string, ReactNode]

/** The four stages of a rescue, worked out from what the agent has really done so far. */
export function Progress({ chat }: { chat: ChatData | null }) {
  const steps = chat?.steps ?? [], asked = steps.findIndex(s => s.data.template === 'visit_question')
  const before = asked < 0 ? steps : steps.slice(0, asked)  // what they say about the delivery is not about the booking
  const last = (kind: string, ok: (data: Step['data']) => boolean = () => true) => (kind === 'visit' ? steps : before).findLast(s => s.kind === kind && ok(s.data))
  const failed = last('delivery_failed'), meant = last('understood', d => d.intent) ?? last('understood', d => d.day || d.slot || d.gave?.length), yes = last('understood', d => d.yes)
  const saved = last('tms_write', d => d.status === 'confirmed' && d.action !== 'opt-out')
  const stopped = chat?.state === 'opted_out', person = chat?.state === 'handed_off' || chat?.with_person
  const booked = chat?.outcome === 'reattempt' && chat.day
  const lost = before.filter(s => s.kind === 'tms_write' && s.data.status === 'asked again').length
  const stages: Stage[] = [
    ['problem', 'Delivery failed', failed ? REASONS[failed.data.reason] : 'The courier could not hand it over.'],
    meant ? ['done', 'We understood', capital(describe(meant)?.[1] ?? '')] : ['next', 'We understand the reply', 'Any way they like to write it.'],
    stopped ? ['done', 'We stopped at once', 'One last message, then nothing more.']
      : yes && saved ? ['done', 'Customer said yes', clock(yes.at)] : ['next', 'We wait for a yes', 'Nothing is saved before this.'],
    saved ? ['done', booked ? 'New delivery booked' : OUTCOMES[chat?.outcome ?? ''] ?? 'Saved', booked ? `${day(chat.day!)}, ${chat.slot}. ${lost ? `The courier system’s answer got lost ${lost === 1 ? 'once' : `${lost} times`}. We asked again, and it is still saved only once.` : 'Saved once.'}` : 'Saved once in the courier system.']
      : ['next', stopped ? 'Nothing is booked' : 'We book it once', 'Never twice.'],
  ]
  const visit = last('visit', () => true)?.data.answer as string | undefined
  if (booked) stages.push(visit === 'came' ? ['done', 'The parcel came', 'The customer told us.']
    : visit ? ['problem', visit === 'unclear' ? 'A person checks the answer' : 'The parcel did not come', 'It goes to the top of the team’s list.']
    : ['next', 'We ask if it came', asked >= 0 ? 'Waiting for the answer.' : 'Once, after the promised time.'])
  else if (chat?.call === 'ringing' || chat?.call === 'answered') stages.push(['next', 'We phone the customer', 'One call, when the message and reminder get no reply.'])
  else if (person) stages.push(['problem', 'A person takes over', 'The team sees the full chat.'])
  return (
    <ol className="progress">{stages.map(([state, title, detail], i) => (
      <li key={i} className={state}><i>{state === 'done' ? <Tick /> : state === 'problem' ? '!' : i + 1}</i><div><h3>{title}</h3><p>{detail}</p></div></li>))}
    </ol>
  )
}

/** The customer's own page. The right side shows judges and the desk what the agent did. */
export function Chat({ id }: { id: string }) {
  const live = useChat(id), { chat, error } = live
  if (!chat && error) return (
    <main><section className="box signin">
      <h1>We could not open this chat</h1>
      <p>{error === 'No such chat' ? 'The link may be cut off or too old. Please open it again from your message.' : error}</p>
      <a className="button main" href="/">Go to the start page</a>
    </section></main>
  )
  if (!chat) return <p className="empty">Opening your chat…</p>
  return (
    <main className="chatpage">
        <section className="box" aria-label="Customer chat">
          <div className="banner" style={{ background: skyOf(chat.pincode) }}><svg viewBox="-215 -88 430 102" aria-hidden="true" dangerouslySetInnerHTML={{ __html: skyline(chat.pincode, 470) }} /></div>
          <header><a href="/" aria-label="Back to start">‹</a><div><h1>{chat.brand} delivery</h1><span>{chat.with_person ? 'You are talking to our team' : chat.paused ? 'Our team will answer you here' : 'by Dellivery'}</span></div></header>
          <ChatBox live={live} chat={chat} />
        </section>
        <section className="box" aria-label="Your order">
          <h2>Your order</h2>
          <Progress chat={chat} />
          <details open={location.hash === '#decisions'}>
            <summary>For the demo: see every decision</summary>
            <p className="small">A real customer does not see this part.</p>
            <ol className="steps" tabIndex={0} aria-label="Steps">{chat.steps.map((s, i) => <StepLine key={i} step={s} />)}</ol>
            <a href={`/console/${id}`}>Open this order as the team</a>
          </details>
        </section>
    </main>
  )
}
