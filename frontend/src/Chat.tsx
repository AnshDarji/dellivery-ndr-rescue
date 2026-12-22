import { useEffect, useRef, useState } from 'react'
import { OUTCOMES, call, clock, day, why } from './api'
import { type Step, StepLine } from './Steps'

export interface Message { id: number; from: 'customer' | 'agent' | 'ops'; text: string; at: string }
interface ChatData {
  brand: string; state: string; pending: boolean; expecting: string | null; language: string; with_person: boolean
  outcome: string | null; day: string | null; slot: string | null; messages: Message[]; steps: Step[]
}

const QUICK: Record<string, { yes: string[]; slot: string[]; day: string[] }> = {
  en: { yes: ['Yes', 'No'], slot: ['Morning', 'Afternoon', 'Evening'], day: ['Tomorrow', 'Day after tomorrow'] },
  hinglish: { yes: ['Haan', 'Nahi'], slot: ['Subah', 'Dopahar', 'Shaam'], day: ['Kal', 'Parso'] },
  hi: { yes: ['हाँ', 'नहीं'], slot: ['सुबह', 'दोपहर', 'शाम'], day: ['कल', 'परसों'] },
  ta: { yes: ['ஆம்', 'இல்லை'], slot: ['காலை', 'மதியம்', 'மாலை'], day: ['நாளை', 'நாளை மறுநாள்'] },
}

export function Bubbles({ messages, mine, working }: { messages: Message[]; mine: 'customer' | 'desk'; working?: boolean }) {
  const end = useRef<HTMLDivElement>(null)
  useEffect(() => { end.current?.scrollIntoView({ block: 'nearest' }) }, [messages.length, working])
  return (
    <div className="bubbles" role="log" aria-live="polite" aria-label="Messages" tabIndex={0}>
      {messages.map(m => (
        <div key={m.id} className={`bubble ${(m.from === 'customer') === (mine === 'customer') ? 'mine' : 'theirs'}`}>
          {m.from === 'ops' && <span className="who">Dellivery team</span>}
          <Linked text={m.text} />
          <time>{clock(m.at)}</time>
        </div>
      ))}
      {working && <div className="bubble theirs dots" aria-label="Working on it"><i /><i /><i /></div>}
      <div ref={end} />
    </div>
  )
}

function Linked({ text }: { text: string }) {
  return <p>{text.split(/(https?:\/\/\S+)/).map((part, i) =>
    i % 2 ? <a key={i} href={part} target="_blank" rel="noreferrer">{part}</a> : part)}</p>
}

export function Chat({ id }: { id: string }) {
  const [chat, setChat] = useState<ChatData | null>(null)
  const [text, setText] = useState('')
  const [waiting, setWaiting] = useState<string | null>(null)
  const [error, setError] = useState('')
  const [behind, setBehind] = useState(false)

  const load = () => call<ChatData>(`/chat/${id}`).then(setChat)
  useEffect(() => {
    load().catch(e => setError(why(e)))
    const timer = setInterval(() => { load().catch(() => {}) }, 4000)
    return () => clearInterval(timer)
  }, [id])

  async function send(value: string) {
    const message = value.trim()
    if (!message || waiting) return
    setText('')
    setError('')
    setWaiting(message)
    try {
      await call(`/chat/${id}`, { text: message, client_id: crypto.randomUUID?.() ?? `${Date.now()}-${Math.random()}` })
      await load()
    } catch (e) {
      setError(why(e))
      setText(message)
    }
    setWaiting(null)
  }

  if (!chat) return <main className="stage"><p className="empty">{error || 'Opening your chat…'}</p></main>
  const quick = QUICK[chat.language] ?? QUICK.en
  const options = chat.state !== 'active' || chat.with_person ? [] : chat.pending ? quick.yes
    : chat.expecting === 'slot' ? quick.slot : chat.expecting === 'day' || chat.expecting === 'want' ? quick.day : []
  const shown = waiting ? [...chat.messages, { id: -1, from: 'customer' as const, text: waiting, at: new Date().toISOString() }] : chat.messages
  return (
    <main className={`stage ${behind ? 'behind' : ''}`}>
      <section className="phone" aria-label="Customer chat">
        <header>
          <a href="/" aria-label="Back to start">‹</a>
          <span className="avatar" aria-hidden="true">{chat.brand[0]}</span>
          <div><h1>{chat.brand} delivery</h1><span>{chat.with_person ? 'You are talking to our team' : 'by Dellivery'}</span></div>
          <button className="switch" onClick={() => setBehind(true)}>Behind the scenes</button>
        </header>
        <Bubbles messages={shown} mine="customer" working={waiting !== null} />
        {chat.state === 'opted_out' && <p className="typing">You said STOP. We will not message you again.</p>}
        {error && <p className="error" role="alert">{error}</p>}
        {options.length > 0 && !waiting && (
          <div className="quick">{options.map(o => <button key={o} onClick={() => send(o)}>{o}</button>)}</div>
        )}
        <form onSubmit={e => { e.preventDefault(); void send(text) }}>
          <input value={text} onChange={e => setText(e.target.value)} placeholder="Type a message" aria-label="Your message" maxLength={2000} />
          <button className="primary" disabled={!text.trim() || waiting !== null}>Send</button>
        </form>
      </section>
      <Behind chat={chat} id={id} close={() => setBehind(false)} />
    </main>
  )
}

/** What a judge or a desk agent would want to know, updated as the chat goes on. */
function Behind({ chat, id, close }: { chat: ChatData; id: string; close: () => void }) {
  const list = useRef<HTMLOListElement>(null)
  useEffect(() => { list.current?.scrollTo({ top: list.current.scrollHeight }) }, [chat.steps.length])
  const saved = chat.steps.filter(s => s.kind === 'tms_write' && s.data.status === 'confirmed')
  const booked = saved.some(s => s.data.action.startsWith('reattempt')) && chat.day
  return (
    <aside className="scenes" aria-label="Behind the scenes">
      <header>
        <div><h2>Behind the scenes</h2><p className="small">Every decision the agent makes, as it happens. The customer never sees this.</p></div>
        <button className="close" onClick={close}>Back to chat</button>
      </header>
      <div className={`ticket ${saved.length ? 'saved' : ''}`}>
        <span className="small">Saved in the courier system</span>
        <strong>{!saved.length ? 'Nothing yet. Waiting for a clear yes.' : booked ? `Delivery on ${day(chat.day!)}, ${chat.slot}` : OUTCOMES[chat.outcome ?? ''] ?? 'Saved'}</strong>
      </div>
      <ol className="steps" ref={list}>{chat.steps.map((s, i) => <StepLine key={i} step={s} />)}</ol>
      <p className="small">The desk sees the same, and can take over. <a href={`/console/${id}`}>Open it in the ops console</a></p>
    </aside>
  )
}
