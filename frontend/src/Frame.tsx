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
      <Footer door={inside ? <button className="link" onClick={logOut}>Log out</button> : <a href="/today">Log in</a>} />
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
    </header>
  )
}

function Footer({ door }: { door: ReactNode }) {
  const road = useRef<HTMLDivElement>(null)
  useEffect(() => drive(road.current!), [])
  return (
    <footer>
      <div className="lane" ref={road} aria-hidden="true"><svg viewBox="-86 -46 128 48" dangerouslySetInnerHTML={{ __html: van }} /></div>
      <div className="wrap">
        <a href="/"><Logo /></a><p>Failed delivery, fixed in one chat. A pilot for Dellivery, with test orders.</p>
        <nav aria-label="More"><a href="/#try">Try the chat</a><a href="/proof">Tests</a><a href={CODE}>Code</a>{door}</nav>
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
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    setError('')
    try { await call('/login', Object.fromEntries(new FormData(e.currentTarget))); done() } catch (problem) { setError(why(problem)) }
  }
  return (
    <main>
      <form className={`box signin ${error ? 'refused' : ''}`} onSubmit={submit}>
        <h1>Log in</h1>
        <p>Here the team helps customers when the agent is not sure.</p>
        <label>Name<input name="username" autoComplete="username" required autoFocus /></label>
        <label>Password<input name="password" type="password" autoComplete="current-password" required /></label>
        <button className="main">Log in</button>
        {error && <p className="error" role="alert">{error}</p>}
        <p className="small">Just looking? <a href="/#try">Try the chat</a>, it needs no login. Judges find the login in the <a href={`${CODE}#readme`}>project README</a>.</p>
      </form>
    </main>
  )
}
