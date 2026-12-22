import { type ReactNode, useCallback, useEffect, useRef, useState } from 'react'
import { OUTCOMES, REASONS, call, clock, day, why } from './api'
import { Scene, Tick } from './parts'
import { type Step, StepLine, describe } from './Steps'

export interface Message { id: number; from: 'customer' | 'agent' | 'ops'; text: string; at: string }
export interface ChatData {
  brand: string; state: string; pending: boolean; expecting: string | null; language: string; with_person: boolean
  outcome: string | null; day: string | null; slot: string | null; messages: Message[]; steps: Step[]
}

/** Replies a customer can tap instead of typing. */
const QUICK: Record<string, { yes: string[]; slot: string[]; want: string[] }> = {
  en: { yes: ['Yes', 'No'], slot: ['Morning', 'Afternoon', 'Evening'], want: ['tomorrow morning', 'tomorrow evening', "I don't want it, take it back", 'STOP'] },
  hinglish: { yes: ['haan ji', 'nahi'], slot: ['Subah', 'Dopahar', 'Shaam'], want: ['kal subah bhej do', 'kal shaam ko aana', 'nahi chahiye, wapas le jao', 'STOP'] },
  hi: { yes: ['हाँ', 'नहीं'], slot: ['सुबह', 'दोपहर', 'शाम'], want: ['कल सुबह भेज दीजिए', 'कल शाम को आना', 'नहीं चाहिए, वापस ले जाओ', 'STOP'] },
  ta: { yes: ['ஆம்', 'இல்லை'], slot: ['காலை', 'மதியம்', 'மாலை'], want: ['நாளை காலை வாருங்கள்', 'நாளை மாலை வாருங்கள்', 'வேண்டாம், திருப்பி அனுப்புங்கள்', 'STOP'] },
}

export function Bubbles({ messages, mine, working }: { messages: Message[]; mine: 'customer' | 'desk'; working?: boolean }) {
  const list = useRef<HTMLDivElement>(null)
  useEffect(() => { list.current?.scrollTo({ top: list.current.scrollHeight }) }, [messages.length, working])
  return (
    <div className="bubbles" role="log" aria-live="polite" aria-label="Messages" tabIndex={0} ref={list}>
      {messages.map(m => (
        <div key={m.id} className={`bubble ${(m.from === 'customer') === (mine === 'customer') ? 'mine' : 'theirs'} ${m.from}`}>
          {m.from === 'ops' && <b>Dellivery team</b>}
          <Linked text={m.text} />
          <time>{clock(m.at)}</time>
        </div>
      ))}
      {working && <div className="bubble theirs dots" aria-label="Working on it"><i /><i /><i /></div>}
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
  const load = useCallback(() => call<ChatData>(`/chat/${id}`).then(setChat), [id])
  useEffect(() => {
    setChat(null)
    setError('')
    if (!id) return
    load().catch(e => setError(why(e)))
    const timer = setInterval(() => { load().catch(() => {}) }, 4000)
    return () => clearInterval(timer)
  }, [id, load])

  async function send(text: string): Promise<boolean> {
    setError('')
    setWaiting(text)
    try {
      await call(`/chat/${id}`, { text, client_id: crypto.randomUUID?.() ?? `${Date.now()}-${Math.random()}` })
      await load()
      return true
    } catch (e) {
      setError(why(e))
      return false
    } finally { setWaiting(null) }
  }
  return { chat, waiting, error, send }
}

export function ChatBox({ live, chat }: { live: ReturnType<typeof useChat>; chat: ChatData }) {
  const { waiting, error, send } = live
  const [text, setText] = useState('')
  const quick = QUICK[chat.language] ?? QUICK.en
  const options = chat.state !== 'active' || chat.with_person ? [] : chat.pending ? quick.yes
    : chat.expecting === 'slot' ? quick.slot : chat.expecting === 'day' || chat.expecting === 'want' ? quick.want : []
  const shown = waiting ? [...chat.messages, { id: -1, from: 'customer' as const, text: waiting, at: new Date().toISOString() }] : chat.messages
  async function submit(value: string) {
    const message = value.trim()
    if (!message || waiting) return
    setText('')
    if (!await send(message)) setText(message)
  }
  return (
    <div className="chatbox">
      <Bubbles messages={shown} mine="customer" working={waiting !== null} />
      {chat.state === 'opted_out' && <p className="small">You said STOP. We will not message you again.</p>}
      {error && <p className="error" role="alert">{error}</p>}
      {options.length > 0 && !waiting && <div className="quick">{options.map(o => <button key={o} onClick={() => submit(o)}>{o}</button>)}</div>}
      <form onSubmit={e => { e.preventDefault(); void submit(text) }}>
        <input value={text} onChange={e => setText(e.target.value)} placeholder="Type a message" aria-label="Your message" maxLength={2000} />
        <button className="main" disabled={!text.trim() || waiting !== null}>Send</button>
      </form>
    </div>
  )
}

const capital = (text: string) => text.charAt(0).toUpperCase() + text.slice(1)

type Stage = ['done' | 'problem' | 'next', string, ReactNode]

/** The four stages of a rescue, worked out from what the agent has really done so far. */
export function Progress({ chat }: { chat: ChatData | null }) {
  const steps = chat?.steps ?? []
  const last = (kind: string, ok: (data: Step['data']) => boolean = () => true) => steps.findLast(s => s.kind === kind && ok(s.data))
  const failed = last('delivery_failed'), meant = last('understood', d => d.intent || d.day || d.slot || d.gave?.length), yes = last('understood', d => d.yes)
  const saved = last('tms_write', d => d.status === 'confirmed' && d.action !== 'opt-out')
  const stopped = chat?.state === 'opted_out', person = chat?.state === 'handed_off' || chat?.with_person
  const booked = chat?.outcome === 'reattempt' && chat.day
  const stages: Stage[] = [
    ['problem', 'Delivery failed', failed ? REASONS[failed.data.reason] : 'The courier could not hand it over.'],
    meant ? ['done', 'We understood', capital(describe(meant)?.[1] ?? '')] : ['next', 'We understand the reply', 'Any way they like to write it.'],
    stopped ? ['done', 'We stopped at once', 'One last message, then nothing more.']
      : yes && saved ? ['done', 'Customer said yes', clock(yes.at)] : ['next', 'We wait for a yes', 'Nothing is saved before this.'],
    saved ? ['done', booked ? 'New delivery booked' : OUTCOMES[chat?.outcome ?? ''] ?? 'Saved', booked ? `${day(chat.day!)}, ${chat.slot}. Saved once.` : 'Saved once in the courier system.']
      : ['next', stopped ? 'Nothing is booked' : 'We book it once', 'Never twice.'],
  ]
  if (person) stages.push(['problem', 'A person takes over', 'The team sees the full chat.'])
  return (
    <ol className="progress">{stages.map(([state, title, detail], i) => (
      <li key={i} className={state}><i>{state === 'done' ? <Tick /> : state === 'problem' ? '!' : i + 1}</i><div><h3>{title}</h3><p>{detail}</p></div></li>))}
    </ol>
  )
}

/** The customer's own page. The right side shows judges and the desk what the agent did. */
export function Chat({ id }: { id: string }) {
  const live = useChat(id), { chat, error } = live
  if (!chat) return <><Scene /><p className="empty">{error || 'Opening your chat…'}</p></>
  return (
    <>
      <Scene />
      <main className="chatpage">
        <section className="box" aria-label="Customer chat">
          <header><a href="/" aria-label="Back to start">‹</a><div><h1>{chat.brand} delivery</h1><span>{chat.with_person ? 'You are talking to our team' : 'by Dellivery'}</span></div></header>
          <ChatBox live={live} chat={chat} />
        </section>
        <section className="box" aria-label="Your order">
          <h2>Your order</h2>
          <Progress chat={chat} />
          <h3>Every decision we made</h3>
          <p className="small">Shown for the demo. A real customer does not see this.</p>
          <ol className="steps" tabIndex={0} aria-label="Steps">{chat.steps.map((s, i) => <StepLine key={i} step={s} />)}</ol>
          <a href={`/console/${id}`}>Open this order as the team</a>
        </section>
      </main>
    </>
  )
}
