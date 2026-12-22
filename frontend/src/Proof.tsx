import { useEffect, useState } from 'react'
import { LANGUAGES, OUTCOMES, call, why } from './api'
import { Footer, Header } from './Landing'

interface Side { booked_once: number; booked_twice: number; not_booked: number; wrongly_confirmed: number; sent_to_desk: number }
interface Lab { chats: number; failure_rate: number; ours: Side; simple: Side }
interface Score { right: number; total: number }
interface Report {
  made_on?: string; chats?: { all: Score; by_language: Record<string, Score>; by_outcome: Record<string, Score> }
  messages?: Record<string, { right: number; missed: number; wrong: number }>; reader?: string
  checker?: { states: number; steps_tried: number; depth: number; violations: number }
}

export function Proof() {
  const [report, setReport] = useState<Report | null>(null)
  const [error, setError] = useState('')
  useEffect(() => { call<Report>('/quality').then(setReport, e => setError(why(e))) }, [])
  return (
    <>
      <Header />
      <main className="proof">
        <h1>Test it yourself</h1>
        <Reliability />
        {error && <p className="error" role="alert">{error}</p>}
        {report?.checker && (
          <section>
            <h2>Every state we can reach, checked</h2>
            <p>A program walks through the conversation in every order it can, with silence, repeated messages and a failing TMS,
              and tests our promises at each step.</p>
            <p className="headline"><strong>{report.checker.violations}</strong> broken promises in {report.checker.states.toLocaleString('en-IN')} states</p>
            <p className="note">Covers {report.checker.depth} steps deep and {report.checker.steps_tried.toLocaleString('en-IN')} steps, for a fixed set of messages. It does not prove we understand every sentence.</p>
          </section>
        )}
        {report?.chats && (
          <section>
            <h2>The 300 sample chats</h2>
            <p>Each chat passes only if the TMS ends up exactly right. 8% of TMS calls fail on purpose.</p>
            <div className="tables">
              <Scores title="By language" scores={report.chats.by_language} names={LANGUAGES} />
              <Scores title="By outcome" scores={report.chats.by_outcome} names={OUTCOMES} />
            </div>
            <p className="note">These chats reuse a small set of sentences and we built our rules after reading them, so this shows the flow is right, not how well we understand real people. The next table is the harder test.</p>
          </section>
        )}
        {report?.messages && (
          <section>
            <h2>Realistic single messages</h2>
            <p>Typos, mixed languages and voice-note style. Read by {report.reader}.</p>
            <table><thead><tr><th>Language</th><th>Right</th><th>Asked again</th><th>Wrong</th></tr></thead>
              <tbody>{Object.entries(report.messages).map(([name, s]) => (
                <tr key={name}><td>{name === 'all' ? 'All' : LANGUAGES[name] ?? 'Tamil in English letters'}</td><td>{s.right}</td><td>{s.missed}</td><td>{s.wrong}</td></tr>))}</tbody></table>
            <p className="note">“Asked again” is safe: the customer gets the question once more, then a person. Some rules were improved after we saw these messages.</p>
          </section>
        )}
      </main>
      <Footer />
    </>
  )
}

function Scores({ title, scores, names }: { title: string; scores: Record<string, Score>; names: Record<string, string> }) {
  return (
    <div><h3>{title}</h3><table><tbody>{Object.entries(scores).map(([code, s]) =>
      <tr key={code}><td>{names[code] ?? code}</td><td>{s.right} of {s.total}</td></tr>)}</tbody></table></div>
  )
}

function Reliability() {
  const [rate, setRate] = useState(30)
  const [lab, setLab] = useState<Lab | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  async function run() {
    setBusy(true)
    setError('')
    try { setLab(await call<Lab>('/lab', { failure_rate: rate / 100 })) } catch (e) { setError(why(e)) }
    setBusy(false)
  }
  const row = (label: string, key: keyof Side) => <tr><td>{label}</td><td>{lab!.simple[key]}</td><td>{lab!.ours[key]}</td></tr>
  return (
    <section className="slip">
      <h2>Break the courier system yourself</h2>
      <p>Choose how often the TMS fails. Half of the failures lose the answer after the booking went through, which is what causes double deliveries.
        100 customers then ask for a delivery, once with a simple agent that just retries, once with ours.</p>
      <label className="range"><span>TMS calls that fail: <strong>{rate}%</strong></span>
        <input type="range" min={0} max={60} step={10} value={rate} onChange={e => setRate(Number(e.target.value))} /></label>
      <button className="primary" onClick={run} disabled={busy}>{busy ? 'Running 200 chats…' : 'Run 100 customers'}</button>
      {error && <p className="error" role="alert">{error}</p>}
      {lab && (
        <table aria-live="polite">
          <thead><tr><th>Out of {lab.chats} customers</th><th>Simple agent</th><th>Ours</th></tr></thead>
          <tbody>
            {row('Booked once', 'booked_once')}
            <tr className="key"><td>Courier sent twice</td><td>{lab.simple.booked_twice}</td><td>{lab.ours.booked_twice}</td></tr>
            {row('Told “booked” when it was not', 'wrongly_confirmed')}
            {row('Not booked', 'not_booked')}
            {row('Passed to a person', 'sent_to_desk')}
          </tbody>
        </table>
      )}
      <p className="note">Runs on our copy of the TMS, so nothing real is booked.</p>
    </section>
  )
}
