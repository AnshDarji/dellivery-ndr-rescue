import { useEffect, useRef, useState } from 'react'
import { type ChatData, WORDS, type useChat } from './Chat'
import { Icon } from './parts'

/** Speaks on the customer's own device. Some browser voices live on a company's server, so those never get an address to read. */
function speak(text: string, locale: string): boolean {
  if (!('speechSynthesis' in window)) return false
  const personal = /\d{6}|DIGIPIN/.test(text)
  const voices = speechSynthesis.getVoices().filter(v => v.lang.replace('_', '-').startsWith(locale.slice(0, 2)) && (v.localService || !personal))
  const voice = voices.find(v => v.lang.replace('_', '-') === locale) ?? voices[0]
  if (!voice) return false
  const words = new SpeechSynthesisUtterance(text)
  words.voice = voice
  words.lang = voice.lang
  speechSynthesis.cancel()
  speechSynthesis.speak(words)
  return true
}
const quiet = () => { if ('speechSynthesis' in window) speechSynthesis.cancel() }

/** Two short tones every three seconds, like an Indian phone. Returns how to stop it. */
function ring(): () => void {
  const sound = new AudioContext(), volume = sound.createGain()
  volume.connect(sound.destination)
  volume.gain.value = 0
  for (const pitch of [400, 425]) { const tone = sound.createOscillator(); tone.frequency.value = pitch; tone.connect(volume); tone.start() }
  const beat = () => { for (const start of [0, .6]) { volume.gain.setValueAtTime(.05, sound.currentTime + start); volume.gain.setValueAtTime(0, sound.currentTime + start + .4) } navigator.vibrate?.([400, 200, 400]) }
  beat()
  const timer = setInterval(beat, 3000)
  return () => { clearInterval(timer); void sound.close() }
}

/** The one phone call to a customer who did not reply. It says our fixed messages, and the keys send ordinary replies. */
export function Phone({ live, chat }: { live: ReturnType<typeof useChat>; chat: ChatData }) {
  const [talking, setTalking] = useState(false)
  const [silent, setSilent] = useState(false)
  const words = WORDS[chat.language] ?? WORDS.en
  const ringing = chat.call === 'ringing' && !talking
  const last = chat.messages.findLast(m => m.from !== 'customer')
  // Everything the agent said since the customer last spoke, then what each key does.
  const said = chat.messages.slice(chat.messages.findLastIndex(m => m.from === 'customer') + 1).filter(m => m.from === 'agent').slice(-2).map(m => m.text)
  const menu = chat.choices.length ? chat.keys : []
  const script = [...said, ...menu.map(k => k.say)].join(' ')
  const button = useRef<HTMLButtonElement>(null)

  const panel = useRef<HTMLDivElement>(null)
  useEffect(() => { if (ringing) { button.current?.focus({ preventScroll: true }); panel.current?.scrollIntoView({ block: 'start', behavior: 'smooth' }); return ring() } }, [ringing])
  const over = talking && !live.waiting && menu.length === 0
  useEffect(() => { if (over) { const later = setTimeout(() => { quiet(); setTalking(false) }, 4000); return () => clearTimeout(later) } }, [over])
  useEffect(() => { if (talking && !live.waiting) setSilent(!speak(script, words.locale)) }, [talking, last?.id, live.waiting])  // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => quiet, [])

  if (!ringing && !talking) return null
  const answer = async (answered: boolean) => { if (answered) setTalking(true); await live.post('/call', { answered }) }
  const hangUp = () => { quiet(); setTalking(false) }
  return (
    <div ref={panel} className={`phone ${ringing ? 'ringing' : ''}`} role="dialog" aria-label={`Dellivery ${words.calling}`}>
      <span className="face"><Icon name="phone" /></span>
      <b>Dellivery</b>
      <span>{ringing ? `${chat.brand} · ${words.calling}` : menu.length || live.waiting ? chat.brand : words.ended}</span>
      {ringing ? (
        <div className="row"><button onClick={() => answer(false)}>{words.decline}</button><button className="main" ref={button} onClick={() => answer(true)}>{words.answer}</button></div>
      ) : <>
        <p aria-live="polite">{live.waiting ? '…' : said.join(' ')}</p>
        {silent && <small>{words.noVoice}</small>}
        {!live.waiting && menu.length > 0 && <div className="keys">{menu.map(k => <button key={k.key} onClick={() => { quiet(); void live.send(k.sends) }}><b>{k.key}</b>{k.say.split(': ')[1].replace(/[.।]$/, '')}</button>)}</div>}
        <div className="row">{menu.length > 0 && <button onClick={() => speak(script, words.locale)}>{words.again}</button>}<button onClick={hangUp}>{words.hangUp}</button></div>
      </>}
    </div>
  )
}
