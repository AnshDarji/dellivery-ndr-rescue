import { useEffect, useState } from 'react'
import photo from './assets/dusk.webp'
import photoSmall from './assets/dusk-small.webp'
import { LANGUAGES, REASONS, call, day, why } from './api'

export function Header({ over }: { over?: boolean }) {
  const here = location.pathname
  return (
    <header className={`top ${over ? 'over' : ''}`}>
      <a className="brand" href="/">NDR Rescue</a>
      <nav>
        <a href="/console" aria-current={here.startsWith('/console') ? 'page' : undefined}>Ops console</a>
        <a href="/proof" aria-current={here.startsWith('/proof') ? 'page' : undefined}>Proof</a>
      </nav>
    </header>
  )
}

export function Footer() {
  if (location.pathname !== '/') return <footer><p>NDR Rescue, a pilot for Dellivery</p><p>Photograph: <a href="https://unsplash.com/photos/tsXADt9ldio">Sid Saxena, Unsplash</a></p></footer>
  return (
    <footer>
      <p>NDR Rescue, a pilot for Dellivery</p>
      <p>Photograph: <a href="https://commons.wikimedia.org/wiki/File:Vallee-brouillard.jpg">Thomas Bresson</a>, <a href="https://creativecommons.org/licenses/by/3.0/">CC BY 3.0</a>, resized</p>
    </footer>
  )
}

export function Landing() {
  return (
    <>
      <main>
        <div className="hero">
          <img src={photo} srcSet={`${photoSmall} 900w, ${photo} 1920w`} sizes="100vw" alt="" width={1920} height={1254} />
          <Header over />
          <div className="opening">
            <div>
              <h1>Failed delivery, fixed in one chat.</h1>
              <p>It asks in their language and books once, after a clear yes.</p>
              <div className="actions">
                <a className="button primary" href="#try">Try it as a customer</a>
                <a className="button quiet" href="/proof">See the proof</a>
              </div>
            </div>
            <Rescue />
          </div>
        </div>
        <Languages />
        <Try />
      </main>
      <Footer />
    </>
  )
}

function Tick() {
  return <svg className="tick" viewBox="0 0 20 20" aria-hidden="true"><path d="M4.5 10.5l3.7 3.7 7.3-8" pathLength={1} /></svg>
}

/** Tomorrow, or Monday when tomorrow is a Sunday: the same rule the agent follows. */
function nextDelivery(): string {
  const inIndia = (ahead: number) =>
    new Date(Date.now() + ahead * 86400000).toLocaleDateString('en-CA', { timeZone: 'Asia/Kolkata' })
  const tomorrow = inIndia(1)
  return day(new Date(tomorrow).getUTCDay() === 0 ? inIndia(2) : tomorrow)
}

const OTHERS = [['Pune', 'Nobody answered', ''], ['Chennai', 'No cash ready', 'Paying online'], ['Mumbai', 'Wrong pincode', 'Address fixed']] as const

/** One rescue, played once: the waiting order settles when the customer's yes arrives. */
function Rescue() {
  const [step, setStep] = useState(0)
  const [run, setRun] = useState(0)
  const booked = nextDelivery()
  useEffect(() => {
    if (matchMedia('(prefers-reduced-motion: reduce)').matches) return setStep(4)
    setStep(0)
    const timers = [900, 2300, 3900, 4600].map((ms, i) => setTimeout(() => setStep(i + 1), ms))
    return () => timers.forEach(clearTimeout)
  }, [run])
  const settled = step >= 4
  const row = (city: string, problem: string, result: string) => (
    <li key={city}><span className="initial" aria-hidden="true">{city[0]}</span><div>{city}<small>{problem}</small></div><span className="result"><Tick />{result}</span></li>
  )
  return (
    <section className="glass rescue" aria-label="An example rescue">
      <header><h2>Failed deliveries</h2><span>Example orders</span></header>
      <ul>
        <li className={settled ? 'open settled' : 'open'}>
          <span className="initial" aria-hidden="true">L</span><div>Lucknow<small>Nobody answered</small></div>
          <span className="result">{settled ? <><Tick />{booked}, morning</> : 'Waiting for a yes'}</span>
        </li>
        {OTHERS.map(([city, problem, result]) => row(city, problem, result || `${booked}, evening`))}
      </ul>
      <div className="exchange" lang="hi-Latn">
        {step >= 1 && <div className="bubble mine">Kal subah bhej do</div>}
        {step >= 2 && <div className="bubble theirs">{booked} ko subah mein deliver karein?</div>}
        {step >= 3 && <div className="bubble mine">Haan ji</div>}
      </div>
      <button className="again" onClick={() => setRun(run + 1)} disabled={!settled}>Play again</button>
    </section>
  )
}

// The real templates from messages.py, filled with an example.
const QUESTIONS: Record<string, [string, string, string]> = {
  en: ['Come tomorrow morning please', 'Should we deliver on Thursday, 24 Dec, in the morning? Reply YES to confirm.', 'Yes'],
  hinglish: ['Kal subah bhej do', 'Guruwar, 24 Dec ko subah mein deliver karein? Confirm karne ke liye HAAN likhein.', 'Haan ji'],
  hi: ['कल सुबह भेज दीजिए', 'गुरुवार, 24 दिसंबर को सुबह में डिलीवर करें? पक्का करने के लिए हाँ लिखें।', 'हाँ'],
  ta: ['நாளை காலை வாருங்கள்', 'வியாழன், 24 டிசம்பர் அன்று காலை டெலிவரி செய்யட்டுமா? உறுதிப்படுத்த ஆம் என அனுப்புங்கள்.', 'ஆம்'],
}

function Languages() {
  const [language, setLanguage] = useState('ta')
  const [asks, question, yes] = QUESTIONS[language]
  return (
    <section className="band languages">
      <div>
        <h2>One question before anything is saved</h2>
        <p>The customer sees the exact day and time. Only a clear yes books it.</p>
        <div className="picker" role="group" aria-label="Show the question in">
          {Object.entries(LANGUAGES).map(([code, name]) => (
            <button key={code} aria-pressed={language === code} onClick={() => setLanguage(code)}>{name}</button>
          ))}
        </div>
      </div>
      <div className="pane" key={language} lang={language === 'hinglish' ? 'hi-Latn' : language}>
        <div className="bubble mine">{asks}</div>
        <div className="bubble theirs">{question}</div>
        <div className="bubble mine">{yes}</div>
      </div>
    </section>
  )
}

function Try() {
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
  const choices = (name: string, options: Record<string, string>, value: string, set: (code: string) => void) =>
    Object.entries(options).map(([code, label]) => (
      <label key={code} className="choice">
        <input type="radio" name={name} checked={value === code} onChange={() => set(code)} />{label}
      </label>
    ))

  return (
    <section className="band try" id="try">
      <div>
        <h2>Try it as a customer</h2>
        <ul className="facts">
          <li>The AI only reads. It never writes to a customer.</li>
          <li>Nothing is saved without a clear yes.</li>
          <li>STOP means stop, even when other systems are down.</li>
        </ul>
      </div>
      <div className="well">
        <div className="card">
          <fieldset><legend>What went wrong at the door?</legend>{choices('reason', REASONS, reason, setReason)}</fieldset>
          <fieldset><legend>Which language do you write in?</legend>{choices('language', LANGUAGES, language, setLanguage)}</fieldset>
          <button className="primary" onClick={start} disabled={busy}>{busy ? 'Creating a test order…' : 'Start the chat'}</button>
          {error && <p className="error" role="alert">{error}</p>}
        </div>
        <p>This creates a test order in the TMS sandbox. Please do not enter real personal details.</p>
      </div>
    </section>
  )
}
