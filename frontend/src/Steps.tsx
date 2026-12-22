import { REASONS, clock, day, deskReason } from './api'

export interface Step { at: string; kind: string; data: Record<string, any> }

const ACTIONS: Record<string, string> = {
  reattempt: 'Book delivery', address: 'Save address', 'payment-mode': 'Switch to online payment', rto: 'Return order', 'opt-out': 'Save STOP',
}
export const actionName = (a: string) => ACTIONS[a.split('#')[0]] + (a.includes('#') ? ' (desk correction)' : '')
// What each fixed template in messages.py is for.
const SAID: Record<string, string> = {
  ask_day: 'Asked which day', ask_slot: 'Asked what time of day', day_unavailable: 'Said that time is not possible', sunday: 'Said there is no Sunday delivery',
  confirm_reattempt: 'Asked for a yes to this day and time', confirm_address_update: 'Asked for a yes to this address',
  confirm_prepaid: 'Asked for a yes to online payment', confirm_rto: 'Asked for a yes to the return',
  done_reattempt: 'Confirmed the booking', done_address_update: 'Confirmed the new address', done_prepaid: 'Sent the payment link', done_rto: 'Confirmed the return',
  ask_line1: 'Asked for house number and street', ask_landmark: 'Asked for a landmark', ask_pincode: 'Asked for the pincode',
  bad_pincode: 'Asked to check the pincode', not_serviceable: 'Said we do not deliver to that pincode', ask_change: 'Asked what to change',
  redirect: 'Steered back to the delivery', no_promise: 'Said the price cannot change', close_politely: 'Closed politely', opt_out: 'Confirmed STOP, once',
  reminder: 'Sent one reminder', handoff: 'Said our team will get in touch', outcome_unclear: 'Said it is not confirmed yet',
}
const PARTS: Record<string, string> = { line1: 'house and street', landmark: 'landmark', pincode: 'pincode', bad_pincode: 'a pincode that cannot be right' }

const MEANING: Record<string, string> = {
  reattempt: 'wants a delivery', address_update: 'address details', prepaid: 'wants to pay online', rto: 'wants to return it',
  opt_out: 'STOP', abuse: 'angry', price: 'asks for money off', human: 'wants a person',
}

export function describe({ kind, data }: Step): [string, string?] | null {
  switch (kind) {
    case 'delivery_failed': return ['Delivery failed', `${REASONS[data.reason]}, attempt ${data.attempt}`]
    case 'understood': {
      const gave = (data.gave ?? []).map((part: string) => PARTS[part])
      const parts = data.intent === 'address_update' || (!data.intent && gave.length) ? gave.length ? gave : ['the address is wrong'] : [data.yes ? 'a clear yes' : data.no && !data.intent ? 'a no' : data.intent ? MEANING[data.intent] : 'not clear, so we ask', data.day && day(data.day), data.slot]
      return [`Understood by ${data.by === 'llm' ? 'the AI' : 'our rules'}`, parts.filter(Boolean).join(', ')]
    }
    case 'asked_ai': return ['The AI saw only this', `“${data.saw}”`]
    case 'said': return [SAID[data.template] ?? 'First message', 'fixed template']
    case 'tms_write': return data.status === 'sending' ? null
      : [`${actionName(data.action)}: ${data.status}`, data.code ?? (data.status === 'confirmed' ? `key ${data.key}…, so repeating it cannot do it twice` : `key ${data.key}…`)]
    case 'handed_to_desk': return ['Passed to the desk', deskReason(data.reason)]
    case 'taken_over': return ['A person took over']
    case 'handed_back': return ['Handed back to the agent']
    case 'desk_replied': return ['The desk wrote to the customer']
    case 'booking_corrected': return ['The desk corrected the booking', `${day(data.old_day)} ${data.old_slot} → ${day(data.day)} ${data.slot}. ${data.why ?? ''}`]
    default: return [kind]
  }
}

export function StepLine({ step }: { step: Step }) {
  const line = describe(step)
  if (!line) return null
  return <li className={`${step.kind} ${step.data.by ?? ''}`}><time>{clock(step.at)}</time><span><strong>{line[0]}</strong>{line[1] && <span className="small">{line[1]}</span>}</span></li>
}

