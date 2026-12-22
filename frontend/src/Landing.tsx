import { useState } from 'react'
import { LANGUAGES, REASONS, call, why } from './api'

export function Header() {
  const here = location.pathname
  return (
    <header className="top">
      <a className="brand" href="/">NDR Rescue</a>
      <nav>
        <a href="/console" aria-current={here.startsWith('/console') ? 'page' : undefined}>Ops console</a>
        <a href="/proof" aria-current={here.startsWith('/proof') ? 'page' : undefined}>Proof</a>
      </nav>
    </header>
  )
}

export function Landing() {
  const [reason, setReason] = useState('CUSTOMER_NOT_REACHABLE')
  const [language, setLanguage] = useState('hinglish')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  async function start() {
    setBusy(true)
    setError('')
    try {
      const { chat } = await call<{ chat: string }>('/demo/start', { reason_code: reason, language })
      location.href = `/chat/${chat}`
    } catch (e) {
      setError(why(e))
      setBusy(false)
    }
  }

  return (
    <>
      <Header />
      <main className="landing">
        <section>
          <h1>A failed delivery, fixed in one short chat.</h1>
          <p className="lead">
            When a cash-on-delivery order fails, this agent messages the customer in their language, agrees on a fix,
            and saves it in the courier system. Once.
          </p>
          <ul className="facts">
            <li>The AI only reads. It never writes to a customer.</li>
            <li>Nothing is saved without a clear yes.</li>
            <li>STOP means stop, even when other systems are down.</li>
          </ul>
        </section>

        <section className="slip" aria-labelledby="try">
          <h2 id="try">Try it as a customer</h2>
          <fieldset>
            <legend>What went wrong at the door?</legend>
            {Object.entries(REASONS).map(([code, label]) => (
              <label key={code} className="choice">
                <input type="radio" name="reason" checked={reason === code} onChange={() => setReason(code)} />{label}
              </label>
            ))}
          </fieldset>
          <fieldset>
            <legend>Which language do you write in?</legend>
            {Object.entries(LANGUAGES).map(([code, label]) => (
              <label key={code} className="choice">
                <input type="radio" name="language" checked={language === code} onChange={() => setLanguage(code)} />{label}
              </label>
            ))}
          </fieldset>
          <button className="primary" onClick={start} disabled={busy}>{busy ? 'Creating a test order…' : 'Start the chat'}</button>
          {error && <p className="error" role="alert">{error}</p>}
          <p className="note">This creates a test order in the TMS sandbox. Please don't enter real personal details.</p>
        </section>
      </main>
      <section className="ask">
        <h2>One question before anything is saved</h2>
        <p>The customer always sees the exact day and time, in their own language. Only a clear yes books it.</p>
        <div className="four">
          {QUESTIONS.map(([language, question, yes]) => (
            <figure key={language}>
              <figcaption>{LANGUAGES[language]}</figcaption>
              <div className="bubble theirs" lang={language === 'hinglish' ? 'hi-Latn' : language}>{question}</div>
              <div className="bubble mine" lang={language === 'hinglish' ? 'hi-Latn' : language}>{yes}</div>
            </figure>
          ))}
        </div>
      </section>
    </>
  )
}

// The real templates from messages.py, filled with an example.
const QUESTIONS = [
  ['en', 'Should we deliver on Thursday, 24 Dec, in the morning? Reply YES to confirm.', 'Yes'],
  ['hinglish', 'Guruwar, 24 Dec ko subah mein deliver karein? Confirm karne ke liye HAAN likhein.', 'Haan ji'],
  ['hi', 'गुरुवार, 24 दिसंबर को सुबह में डिलीवर करें? पक्का करने के लिए हाँ लिखें।', 'हाँ'],
  ['ta', 'வியாழன், 24 டிசம்பர் அன்று காலை டெலிவரி செய்யட்டுமா? உறுதிப்படுத்த ஆம் என அனுப்புங்கள்.', 'ஆம்'],
] as const
