import { type FormEvent, type ReactNode, useCallback, useEffect, useRef, useState } from 'react'
import { ApiError, call, why } from './api'
import { van } from './art'
import { Find } from './Cities'
import { PauseNote } from './Console'
import { Icon, Logo, Scene } from './parts'
import { stillness, truck } from './truck'

const CODE = 'https://github.com/AnshDarji/dellivery-ndr-rescue'

/** Is a team member logged in? The browser remembers the last answer, so the page opens at once, and the server confirms it. */
function useLogin(needed: boolean) {
  const remembered = localStorage.getItem('team') === 'in'
  const [inside, setInside] = useState<boolean | null>(remembered || (needed ? null : false))
  const [error, setError] = useState('')
  const know = (yes: boolean) => { localStorage.setItem('team', yes ? 'in' : 'out'); setInside(yes); if (!yes) sessionStorage.clear() }
  const check = useCallback(() => { call('/counts').then(() => know(true), e => e instanceof ApiError && e.status === 401 ? know(false) : setError(why(e))) }, [])
  useEffect(() => { if (needed || remembered) check() }, [])  // a visitor on a public page is never asked
  useEffect(() => {  // the login ran out while a page was open: show the form again
    const out = () => { if (localStorage.getItem('team') === 'in') know(false) }
    addEventListener('signed-out', out)
    return () => removeEventListener('signed-out', out)
  }, [])
  const logOut = () => { localStorage.setItem('team', 'out'); sessionStorage.clear(); void call('/logout', {}).finally(() => location.assign('/')) }
  return { inside, error, check, logOut }
}

/** The same top and bottom on every page. A `team` page shows the login first. */
export function Frame({ team = false, scene = true, children }: { team?: boolean; scene?: boolean; children: ReactNode }) {
  const { inside, error, check, logOut } = useLogin(team)
  const door = inside ? <button onClick={logOut}><Icon name="person" />Log out</button> : <a className="button" href="/today"><Icon name="person" />Log in</a>
  return (
    <>
      {scene && <Scene />}
      <Header search={inside === true} over={!scene} door={door} />
      {!team ? children : inside === null ? <p className="empty">{error || 'Opening…'}</p> : inside ? <><PauseNote />{children}</> : <Login done={check} />}
      <Footer inside={inside === true} logOut={logOut} />
    </>
  )
}

function Header({ search, over, door }: { search: boolean; over: boolean; door: ReactNode }) {
  const here = location.pathname
  const link = (to: string, label: string, also = to) => {
    const now = here.startsWith(to) || here.startsWith(also)
    return <a href={to} aria-current={now ? 'page' : undefined}>{label}{now && <i />}</a>
  }
  return (
    <header className={`nav wrap ${over ? 'over' : ''}`}>
      <a className="brand" href="/"><Logo /></a>
      <nav aria-label="Pages">{link('/today', 'Today')}{link('/cities', 'Cities', '/city/')}{link('/console', 'Orders')}{link('/results', 'Results')}{link('/proof', 'Tests')}</nav>
      {search && <Find />}
      {door}
      {!search && <a className="button main try-it" href="/#try">Try the chat<Icon name="goes" /></a>}
    </header>
  )
}

const SITEMAP: [string, [string, string][]][] = [
  ['See it', [['How it works', '/#how'], ['Try the chat', '/#try'], ['Tests', '/proof']]],
  ['For the team', [['Today', '/today'], ['Cities', '/cities'], ['Orders', '/console'], ['Results', '/results']]],
  ['The project', [['Code on GitHub', CODE], ['How it is built', `${CODE}/blob/main/ARCHITECTURE.md`], ['What broke, and the fix', `${CODE}/blob/main/docs/build-log.md`], ['Ready or not', `${CODE}/blob/main/docs/RELEASE.md`]]],
]

function Footer({ inside, logOut }: { inside: boolean; logOut: () => void }) {
  const road = useRef<HTMLDivElement>(null)
  useEffect(() => drive(road.current!), [])
  return (
    <footer>
      <div className="lane" ref={road} aria-hidden="true"><svg viewBox="-86 -46 128 48" dangerouslySetInnerHTML={{ __html: van }} /></div>
      <div className="wrap">
        <div className="sitemap">
          <div><a href="/" aria-label="Start page"><Logo /></a><p>We message the customer after a failed delivery, agree on a new day, and book it once.</p>
            {inside ? <button onClick={logOut}><Icon name="person" />Log out</button> : <a className="button" href="/today"><Icon name="person" />Log in</a>}</div>
          {SITEMAP.map(([title, links]) => <nav key={title} aria-label={title}><h2>{title}</h2><ul>{links.map(([name, to]) => <li key={name}><a href={to}>{name}</a></li>)}</ul></nav>)}
        </div>
        <div className="closing"><span>A pilot for Dellivery. Test orders only, no real customers.</span>
          <button onClick={() => scrollTo({ top: 0, behavior: stillness() ? 'instant' : 'smooth' })}>Back to top<Icon name="up" /></button></div>
      </div>
    </footer>
  )
}

/** The truck on the footer's road drives to where the mouse is. Without a mouse it drives in once, when the footer comes into view. */
function drive(road: HTMLElement) {
  const svg = road.querySelector('svg')!, driver = truck(road.querySelector('.van')!)
  let at = Number(sessionStorage.getItem('truck') ?? .08), goal = at, frame = 0  // it drives on where it was on the last page
  const place = () => { svg.style.transform = `translateX(${at * (road.clientWidth - svg.clientWidth)}px)` }
  function step() {
    const before = at
    at += (goal - at) * .06
    sessionStorage.setItem('truck', at.toFixed(3))
    driver.push((at - before) * road.clientWidth)
    place()
    frame = Math.abs(goal - at) > .001 ? requestAnimationFrame(step) : 0
  }
  const go = (to: number) => { goal = Math.max(0, Math.min(1, to)); frame ||= requestAnimationFrame(step) }
  place()
  addEventListener('resize', place)
  if (stillness()) return () => removeEventListener('resize', place)
  let near = false
  const seen = new IntersectionObserver(([e]) => { near = e.isIntersecting; if (near && at < .1) go(.3) })
  const follow = (e: PointerEvent) => { if (near && e.pointerType === 'mouse') go(e.clientX / innerWidth) }
  seen.observe(road)
  addEventListener('pointermove', follow, { passive: true })
  return () => { seen.disconnect(); removeEventListener('pointermove', follow); removeEventListener('resize', place); cancelAnimationFrame(frame); driver.stop() }
}

function Login({ done }: { done: () => void }) {
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    setError('')
    setBusy(true)
    try { await call('/login', Object.fromEntries(new FormData(e.currentTarget))); done() } catch (problem) { setError(why(problem)) }
    setBusy(false)
  }
  return (
    <main>
      <form className={`box signin ${error ? 'refused' : ''}`} onSubmit={submit}>
        <h1>Log in</h1>
        <p>Here the team helps customers when the agent is not sure.</p>
        <label>Name<input name="username" autoComplete="username" required autoFocus /></label>
        <label>Password<input name="password" type="password" autoComplete="current-password" required /></label>
        <button className="main" disabled={busy} aria-busy={busy}>{busy ? 'Checking…' : 'Log in'}</button>
        {error && <p className="error" role="alert">{error}</p>}
        <p className="small">Just looking? <a href="/#try">Try the chat</a>, it needs no login. Judges find the login in the <a href={`${CODE}#readme`}>project README</a>.</p>
      </form>
    </main>
  )
}
