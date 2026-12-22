import { useEffect, useRef, useState } from 'react'
import { call, clock, why } from './api'

export interface Message { id: number; from: 'customer' | 'agent' | 'ops'; text: string; at: string }
interface ChatData {
  brand: string; state: string; pending: boolean; expecting: string | null; language: string; with_person: boolean; messages: Message[]
}

const QUICK: Record<string, { yes: string[]; slot: string[]; day: string[] }> = {
  en: { yes: ['Yes', 'No'], slot: ['Morning', 'Afternoon', 'Evening'], day: ['Tomorrow', 'Day after tomorrow'] },
  hinglish: { yes: ['Haan', 'Nahi'], slot: ['Subah', 'Dopahar', 'Shaam'], day: ['Kal', 'Parso'] },
  hi: { yes: ['हाँ', 'नहीं'], slot: ['सुबह', 'दोपहर', 'शाम'], day: ['कल', 'परसों'] },
  ta: { yes: ['ஆம்', 'இல்லை'], slot: ['காலை', 'மதியம்', 'மாலை'], day: ['நாளை', 'நாளை மறுநாள்'] },
}

export function Bubbles({ messages, mine }: { messages: Message[]; mine: 'customer' | 'desk' }) {
  const end = useRef<HTMLDivElement>(null)
  useEffect(() => { end.current?.scrollIntoView({ block: 'nearest' }) }, [messages.length])
  return (
    <div className="bubbles" role="log" aria-live="polite">
      {messages.map(m => (
        <div key={m.id} className={`bubble ${(m.from === 'customer') === (mine === 'customer') ? 'mine' : 'theirs'}`}>
          {m.from === 'ops' && <span className="who">Dellivery team</span>}
          <Linked text={m.text} />
          <time>{clock(m.at)}</time>
        </div>
      ))}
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

  if (!chat) return <main className="phone"><p className="empty">{error || 'Opening your chat…'}</p></main>
  const quick = QUICK[chat.language] ?? QUICK.en
  const options = chat.state !== 'active' || chat.with_person ? [] : chat.pending ? quick.yes
    : chat.expecting === 'slot' ? quick.slot : chat.expecting === 'day' || chat.expecting === 'want' ? quick.day : []
  const shown = waiting ? [...chat.messages, { id: -1, from: 'customer' as const, text: waiting, at: new Date().toISOString() }] : chat.messages
  return (
    <main className="phone">
      <header>
        <a href="/" aria-label="Back to start">‹</a>
        <div><strong>{chat.brand} delivery</strong><span>{chat.with_person ? 'You are talking to our team' : 'by Dellivery'}</span></div>
        <a className="switch" href={`/console/${id}`}>See it in the console</a>
      </header>
      <Bubbles messages={shown} mine="customer" />
      {waiting && <p className="typing">Working on it…</p>}
      {chat.state === 'opted_out' && <p className="typing">You said STOP. We won't message you again.</p>}
      {error && <p className="error" role="alert">{error}</p>}
      {options.length > 0 && !waiting && (
        <div className="quick">{options.map(o => <button key={o} onClick={() => send(o)}>{o}</button>)}</div>
      )}
      <form onSubmit={e => { e.preventDefault(); void send(text) }}>
        <input value={text} onChange={e => setText(e.target.value)} placeholder="Type a message" aria-label="Your message" maxLength={2000} autoFocus />
        <button className="primary" disabled={!text.trim() || waiting !== null}>Send</button>
      </form>
    </main>
  )
}
