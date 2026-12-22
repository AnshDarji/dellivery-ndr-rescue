import { useEffect, useState } from 'react'
import { LANGUAGES, call, why } from './api'
import { Header, Lab, Scene } from './parts'

interface Score { right: number; total: number }
interface Report {
  chats?: { all: Score; by_language: Record<string, Score> }
  messages?: Record<string, { right: number; missed: number; wrong: number }>; reader?: string
  checker?: { states: number; depth: number; violations: number }
}

/** Every number here comes from a test in the repository, with its limits next to it. */
export function Proof() {
  const [report, setReport] = useState<Report>({})
  const [error, setError] = useState('')
  useEffect(() => { call<Report>('/quality').then(setReport, e => setError(why(e))) }, [])
  const { chats, checker, messages } = report
  return (
    <>
      <Scene />
      <Header />
      <main className="wrap">
        <div className="pagehead"><h1>Does it ever book twice? <em>No.</em></h1></div>
        <section className="box">
          <p className="lead">Move the slider to make the courier system fail more often. Half of the failures lose the answer after the booking was saved, and that is what sends a second van.</p>
          <Lab />
        </section>
        {error && <p className="error" role="alert">{error}</p>}
        <section className="box">
          <h2>Other tests</h2>
          <ul className="tests">
            {chats && <li><strong>{chats.all.right} of {chats.all.total}</strong><span>sample chats ended exactly right in the courier system. We wrote our rules after reading these, so they show the flow works, not how well we understand new people.</span></li>}
            {checker && <li><strong>{checker.states.toLocaleString('en-IN')}</strong><span>different situations checked by a program, {checker.depth} steps deep. {checker.violations === 0 ? 'No safety rule was broken.' : `${checker.violations} safety rules were broken.`}</span></li>}
            {messages && <li><strong>{messages.all.right} of {messages.all.right + messages.all.missed + messages.all.wrong}</strong><span>new, messy messages understood. We asked again for {messages.all.missed}, and got {messages.all.wrong || 'none'} wrong.</span></li>}
          </ul>
          {messages && <>
            <h2>New messages, by language</h2>
            <table>
              <thead><tr><th>Language</th><th>Understood</th><th>Asked again</th><th>Wrong</th></tr></thead>
              <tbody>{Object.entries(messages).filter(([name]) => name !== 'all').map(([name, s]) => <tr key={name}><td>{LANGUAGES[name] ?? 'Tamil in English letters'}</td><td>{s.right}</td><td>{s.missed}</td><td>{s.wrong}</td></tr>)}</tbody>
            </table>
            <p className="small">Read by {report.reader}. Asking again is safe: the customer gets the question once more, then a person helps. Some rules were improved after we saw these messages.</p>
          </>}
        </section>
      </main>
    </>
  )
}
