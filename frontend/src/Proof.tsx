import { useEffect, useState } from 'react'
import { LANGUAGES, call, why } from './api'
import { Count } from './motion'
import { Lab } from './parts'

interface Score { right: number; total: number }
interface Report {
  chats?: { all: Score; by_language: Record<string, Score> }
  messages?: Record<string, { right: number; missed: number; wrong: number }>; reader?: string
  crash?: { chats: number; kills: number; seconds: number; exactly_right: number; booked_twice: number }
  checker?: { states: number; depth: number; violations: number }
}

/** Every number here comes from a test in the repository, with its limits next to it. */
export function Proof() {
  const [report, setReport] = useState<Report>({})
  const [error, setError] = useState('')
  useEffect(() => { call<Report>('/quality').then(setReport, e => setError(why(e))) }, [])
  const { chats, checker, crash, messages } = report
  return (
    <>
      <main className="wrap">
        <div className="pagehead"><h1>Does it ever book twice? <em>No.</em></h1></div>
        <section className="box">
          <p className="lead">Sometimes a courier system saves a booking but fails before it says so. Simple software then books again, and a second van comes. Move the slider to make it fail more often.</p>
          <Lab />
        </section>
        {error && <p className="error" role="alert">{error}</p>}
        <section className="box">
          <h2>Other tests</h2>
          <ul className="tests">
            {chats && <li><strong><Count>{`${chats.all.right} of ${chats.all.total}`}</Count></strong><span>sample chats ended with the right booking. We knew these chats while building, so they do not show how well we understand new people.</span></li>}
            {crash && <li><strong><Count>{`${crash.exactly_right} of ${crash.chats}`}</Count></strong><span>chats ended with the right booking while we killed our own server {crash.kills} times in {crash.seconds} seconds and one courier call in four failed. {crash.booked_twice === 0 ? 'Nobody was booked twice.' : `${crash.booked_twice} were booked twice.`} The courier system here is our copy.</span></li>}
            {checker && <li><strong><Count>{checker.states.toLocaleString('en-IN')}</Count></strong><span>situations tried by a program, up to {checker.depth} steps long. {checker.violations === 0 ? 'It never broke a safety rule.' : `${checker.violations} safety rules were broken.`}</span></li>}
            {messages && <li><strong><Count>{`${messages.all.right} of ${messages.all.right + messages.all.missed + messages.all.wrong}`}</Count></strong><span>new messages understood on the very first try, by our rules alone. {messages.all.missed} times we would have asked again. {messages.all.wrong} we read wrongly, and nothing is saved without a yes.</span></li>}
          </ul>
          {messages && <details>
            <summary>See the new messages by language</summary>
            <table>
              <thead><tr><th>Language</th><th>Understood</th><th>Asked again</th><th>Wrong</th></tr></thead>
              <tbody>{Object.entries(messages).filter(([name]) => name !== 'all').map(([name, s]) => <tr key={name}><td>{LANGUAGES[name] ?? 'Tamil in English letters'}</td><td>{s.right}</td><td>{s.missed}</td><td>{s.wrong}</td></tr>)}</tbody>
            </table>
            <p className="small">Read by {report.reader}. Asking again is safe: the customer gets the question once more, then a person helps. This was the first run, before we changed anything. The writers had never seen our work.</p>
          </details>}
        </section>
      </main>
    </>
  )
}
