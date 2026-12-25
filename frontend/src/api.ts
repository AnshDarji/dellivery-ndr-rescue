export class ApiError extends Error {
  status: number
  instead?: string
  constructor(status: number, message: string, instead?: string) { super(message); this.status = status; this.instead = instead }
}

export async function call<T>(path: string, body?: unknown): Promise<T> {
  let response: Response
  try {
    response = await fetch(`/api${path}`, body === undefined ? {} : {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
    })
  } catch {
    throw new ApiError(0, 'No connection. Check your internet and try again.')
  }
  const data = await response.json().catch(() => null)
  if (!response.ok) {
    if (response.status === 401) dispatchEvent(new Event('signed-out'))
    const detail = typeof data?.detail === 'string' ? data.detail : 'The server did not answer properly. Please send it again.'
    throw new ApiError(response.status, detail, data?.instead)
  }
  return data as T
}

export const why = (e: unknown) => (e instanceof Error ? e.message : 'The page could not finish that. Please reload it.')

export const LANGUAGES: Record<string, string> = { en: 'English', hinglish: 'Hinglish', hi: 'हिन्दी', ta: 'தமிழ்' }
export const REASONS: Record<string, string> = {
  CUSTOMER_NOT_REACHABLE: 'Nobody answered', ADDRESS_ISSUE: 'Address problem', FUTURE_DELIVERY_REQUESTED: 'Asked for later',
  CUSTOMER_REFUSED: 'Refused at door', COD_NOT_READY: 'No cash ready',
}
export const OUTCOMES: Record<string, string> = {
  reattempt: 'Delivery booked', address_update: 'Address fixed', prepaid: 'Paying online', rto: 'Return confirmed',
  opt_out: 'Said STOP', close_politely: 'Closed politely', no_promise: 'Asked for money off', redirect: 'Off topic',
  no_reply: 'No reply', by_team: 'Finished by the team', open: 'In progress',
}
const DESK: Record<string, string> = {
  no_reply: 'No reply after one reminder', customer_asked: 'Asked for a person', not_understood: 'We could not understand them', no_day_fits: 'No free day suits them',
  pincode: 'Pincode did not work twice', change_after_done: 'Wants a change',
  book_delivery: 'A delivery still has to be booked', write_outcome_unknown: 'Courier did not confirm. We keep checking',
  changed_while_unknown: 'Changed their mind. We check the courier',
  already_done_differently: 'Courier has a different booking', opt_out_not_saved: 'STOP not saved with the courier yet',
  no_payment_link: 'No payment link from the courier', promise_broken: 'The parcel did not come', our_mistake: 'Our agent failed on a message', wish_after_stop: 'No more messages, but still wants the parcel', visit_unclear: 'Unclear if the parcel came',
}
/** The courier system's own words, in plain English. */
export const EVENTS: Record<string, string> = {
  NDR: 'Delivery failed', DELIVERY_FAILED: 'Delivery failed', REATTEMPT_SCHEDULED: 'New delivery booked', ADDRESS_UPDATED: 'Address updated',
  PAYMENT_LINK_SENT: 'Payment link sent', RTO_CONFIRMED: 'Return confirmed', CUSTOMER_OPTED_OUT: 'Customer said STOP',
}
/** What a customer can ask the rider for. The courier gets the same words. */
export const REQUESTS: Record<string, string> = { call_first: 'call before coming', neighbour: 'leave it with a neighbour', guard: 'give it to the security guard' }
export const VISITS: Record<string, string> = { came: 'It came', nobody: 'Nobody came', not_received: 'Did not get it', unclear: 'Not clear', asked: 'No answer yet' }
export const deskReason = (code: string) =>
  DESK[code] ?? (code.startsWith('brand_does_not_allow') ? 'This brand wants a person to decide'
    : code.startsWith('tms_rejected') ? `Courier refused it (${code.split(':')[1]})` : code)

export const time = (at: string) =>
  new Date(at).toLocaleString('en-IN', { timeZone: 'Asia/Kolkata', day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit' })
export const clock = (at: string) =>
  new Date(at).toLocaleTimeString('en-IN', { timeZone: 'Asia/Kolkata', hour: 'numeric', minute: '2-digit' })
/** The time, with the day too when it was not today. */
export const stamp = (at: string) => new Date(at).toDateString() === new Date().toDateString() ? clock(at) : time(at)
export const day = (date: string, locale = 'en-IN') =>
  new Date(`${date}T12:00:00Z`).toLocaleDateString(locale, { weekday: 'short', day: 'numeric', month: locale === 'en-IN' ? 'short' : 'long' })
export const ago = (at: string) => {
  const minutes = Math.max(0, Math.round((Date.now() - Date.parse(at)) / 60000))
  return minutes < 1 ? 'just now' : minutes < 60 ? `${minutes} min` : minutes < 2880 ? `${Math.round(minutes / 60)} h` : `${Math.round(minutes / 1440)} days`
}
export const rupees = (n: number) => `₹${n.toLocaleString('en-IN', { maximumFractionDigits: 2 })}`

/** Asks the server, and shows the numbers of the last visit until the answer is here. Only totals are kept, and only until the tab is closed. */
export const lastTime = <T,>(path: string): T | null => JSON.parse(sessionStorage.getItem(path) ?? 'null')
export const callAndKeep = <T,>(path: string) => call<T>(path).then(data => { sessionStorage.setItem(path, JSON.stringify(data)); return data })
