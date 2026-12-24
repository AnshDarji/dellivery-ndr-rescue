import { LANGUAGES, REASONS, REQUESTS, VISITS, clock, day, deskReason } from './api'

export interface Step { at: string; kind: string; data: Record<string, any> }

const ACTIONS: Record<string, string> = {
  reattempt: 'Book delivery', address: 'Save address', 'payment-mode': 'Switch to online payment', rto: 'Return order', 'opt-out': 'Save STOP',
}
export const actionName = (a: string) => ACTIONS[a.split('#')[0]] + (a.includes('#') ? ' (team change)' : '')
// What each fixed template in messages.py is for.
const SAID: Record<string, string> = {
  ask_want: 'Asked if they still want the order', ask_cod: 'Asked: pay online, or another day', ask_day: 'Asked which day', ask_slot: 'Asked what time of day', day_unavailable: 'Said that time is not possible', sunday: 'Said there is no Sunday delivery',
  confirm_reattempt: 'Asked for a yes to this day and time', confirm_address_update: 'Asked for a yes to this address',
  confirm_prepaid: 'Asked for a yes to online payment', confirm_rto: 'Asked for a yes to the return',
  done_reattempt: 'Confirmed the booking', done_address_update: 'Confirmed the new address', done_prepaid: 'Sent the payment link', done_rto: 'Confirmed the return',
  ask_line1: 'Asked for house number and street', ask_landmark: 'Asked for a landmark', ask_pincode: 'Asked for the pincode',
  bad_pincode: 'Asked to check the pincode', not_serviceable: 'Said we do not deliver to that pincode', ask_change: 'Asked what to change',
  nobody_came: 'Said sorry, and noted that nobody came', who_we_are: 'Said who we are and that we never ask for an OTP', who_we_are_amount: 'Said who we are, with the order amount to check', no_otp: 'Warned not to share an OTP',
  confirm_reattempt_with: 'Asked for a yes to this day, time and request', visit_question: 'Asked if the parcel came', visit_came: 'Said thank you', visit_missed: 'Noted it, and said our team will look',
  redirect: 'Steered back to the delivery', no_promise: 'Said the price cannot change', close_politely: 'Closed politely', opt_out: 'Confirmed STOP, once',
  reminder: 'Sent one reminder', handoff: 'Said our team will get in touch', outcome_unclear: 'Said it is not confirmed yet',
}
const PARTS: Record<string, string> = { line1: 'house and street', landmark: 'landmark', digipin: 'the exact place', area: 'the area', pincode: 'pincode', bad_pincode: 'a pincode that cannot be right' }

const MEANING: Record<string, string> = {
  reattempt: 'wants a delivery', address_update: 'address details', prepaid: 'wants to pay online', rto: 'wants to return it',
  opt_out: 'STOP', abuse: 'angry', price: 'asks for money off', human: 'wants a person', who: 'asks who we are',
}

export function describe({ kind, data }: Step): [string, string?] | null {
  switch (kind) {
    case 'delivery_failed': return ['Delivery failed', `${REASONS[data.reason]}, attempt ${data.attempt}`]
    case 'understood': {
      const gave = (data.gave ?? []).map((part: string) => PARTS[part])
      const parts = data.intent === 'address_update' || (!data.intent && gave.length) ? gave.length ? gave : ['the address is wrong'] : [data.yes ? 'a clear yes' : data.no && !data.intent ? 'a no' : data.intent ? MEANING[data.intent] : !data.day && !data.slot && 'not clear, so we ask again', data.day && day(data.day), data.slot, data.nobody_came && 'says nobody came']
      for (const code of data.requests ?? []) parts.push(`asks the rider to ${REQUESTS[code]}`)
      return [data.by === 'llm' ? 'The AI understood' : 'We understood', parts.filter(Boolean).join(', ')]
    }
    case 'looks_like': return ['It looked like an example we know', `“${data.example}”`]
    case 'asked_ai': return ['The AI saw only this', `“${data.saw}”`]
    case 'said': return [SAID[data.template] ?? 'Sent the first message']
    case 'tms_write': return data.status === 'sending' ? null
      : data.status === 'asked again' ? ['No answer from the courier system', 'It may be saved or not. We asked again with the same key.']
      : [`${actionName(data.action)}: ${data.status === 'confirmed' ? 'saved' : data.status}`, data.code ?? (data.status === 'confirmed' ? 'The courier system saved it. It cannot be saved twice.' : undefined)]
    case 'handed_to_desk': return ['Passed to the team', deskReason(data.reason)]
    case 'visit': return ['Did the parcel come?', `${VISITS[data.answer]}. Promised: ${day(data.day)}, ${data.slot}`]
    case 'language_chosen': return ['The customer chose a language', LANGUAGES[data.language]]
    case 'phoned': return ['Phoned the customer', 'One call per order, by day only']
    case 'call_answered': return ['The customer picked up']
    case 'call_declined': return ['The customer declined the call']
    case 'taken_over': return ['A person took over']
    case 'handed_back': return ['Handed back to the agent']
    case 'finished_by_team': return ['The team finished this order']
    case 'promise_stopped': return ['A promise of money was stopped', 'A team member wrote it. It was not sent.']
    case 'desk_replied': return ['The team wrote to the customer']
    case 'booking_corrected': return ['The team changed the booking', `${day(data.old_day)} ${data.old_slot} → ${day(data.day)} ${data.slot}. ${data.why ?? ''}`]
    default: return [kind]
  }
}

export function StepLine({ step }: { step: Step }) {
  const line = describe(step)
  if (!line) return null
  return <li className={`${step.kind} ${step.data.by ?? ''}`}><time>{clock(step.at)}</time><span><strong>{line[0]}</strong>{line[1] && <span className="small">{line[1]}</span>}</span></li>
}

