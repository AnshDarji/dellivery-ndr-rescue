import { useEffect, useRef, useState } from 'react'
import { Icon } from './parts'

export type Picked = Record<string, string[]>
export interface Choice { value: string; label: string; n: number }
export interface Group { key: string; title: string; choices: Choice[] }

export const anyPicked = (picked: Picked) => Object.values(picked).some(values => values.length > 0)
const count = (n: number, [one, many]: [string, string]) => `${n.toLocaleString('en-IN')} ${n === 1 ? one : many}`

/** Reads what was picked from the address of the page, so a filtered list can be sent to a colleague as a link. */
export function fromAddress(keys: string[]): Picked {
  const query = new URLSearchParams(location.search)
  return Object.fromEntries(keys.map(key => [key, query.getAll(key).filter(Boolean)]))
}
/** Writes it back. What is not picked leaves no trace in the address. */
export function toAddress(path: string, picked: Picked, more: Record<string, string>) {
  const query = new URLSearchParams([...Object.entries(more).filter(([, v]) => v), ...Object.entries(picked).flatMap(([key, values]) => values.map(v => [key, v]))])
  const old = new URLSearchParams(location.search)
  if (old.has('sample')) query.set('sample', '')
  history.replaceState(null, '', `${path}${query.size ? `?${query}` : ''}`)
}

const MANY = 12
/** One group of the filter. A long one, such as all cities, shows the largest and has a search field. */
function Choices({ group: { title, choices }, chosen, toggle }: { group: Group; chosen: string[]; toggle: (value: string) => void }) {
  const [words, setWords] = useState(''), long = choices.length > MANY
  const found = choices.filter(c => c.label.toLowerCase().includes(words.trim().toLowerCase()))
  const shown = long && !words.trim() ? found.filter((c, i) => i < MANY || chosen.includes(c.value)) : found.slice(0, 40)
  if (!choices.length) return null
  return (
    <fieldset><legend>{title}</legend>
      {long && <input type="search" value={words} placeholder={`Search ${choices.length}`} aria-label={`Search in ${title}`} onChange={e => setWords(e.target.value)} />}
      {shown.map(c => <label key={c.value} className={c.n ? '' : 'none'}><input type="checkbox" checked={chosen.includes(c.value)} onChange={() => toggle(c.value)} /><span>{c.label}</span><small>{c.n.toLocaleString('en-IN')}</small></label>)}
      {!shown.length && <p className="small">Nothing found.</p>}
    </fieldset>
  )
}

/** The same tools above every long list: a filter, an order to sort by, and what is picked as chips that can be removed. */
export function ListTools({ groups, picked, pick, sort, sorts, setSort, total, noun }: {
  groups: Group[]; picked: Picked; pick: (next: Picked) => void
  sort: string; sorts: [string, string][]; setSort: (sort: string) => void; total: number | null; noun: [string, string]
}) {
  const sheet = useRef<HTMLDialogElement>(null)
  const chosen = groups.flatMap(g => (picked[g.key] ?? []).map(value => ({ key: g.key, value, label: g.choices.find(c => c.value === value)?.label ?? value })))
  const toggle = (key: string, value: string) => pick({ ...picked, [key]: picked[key]?.includes(value) ? picked[key].filter(v => v !== value) : [...picked[key] ?? [], value] })
  const clear = () => pick(Object.fromEntries(groups.map(g => [g.key, []])))
  useEffect(() => {  // a click beside the sheet closes it
    const el = sheet.current!, away = (e: MouseEvent) => { if (e.target === el) el.close() }
    el.addEventListener('click', away)
    return () => el.removeEventListener('click', away)
  }, [])
  return (
    <div className="tools">
      <div className="toolrow"><button aria-haspopup="dialog" onClick={() => sheet.current!.showModal()}><Icon name="filter" />Filter{chosen.length > 0 && <small className="howmany">{chosen.length}</small>}</button>
      <label className="sortby"><span>Sort by</span><select value={sort} onChange={e => setSort(e.target.value)}>{sorts.map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></label></div>
      {chosen.length > 0 && <div className="chips">{chosen.map(c => <button key={c.key + c.value} aria-label={`Remove ${c.label}`} onClick={() => toggle(c.key, c.value)}>{c.label}<Icon name="close" /></button>)}<button className="plain" onClick={clear}>Clear all</button></div>}
      <dialog className="sheet" ref={sheet} aria-label="Filter">
        <div>
          <header><h2>Filter</h2><button className="shut" aria-label="Close" onClick={() => sheet.current!.close()}><Icon name="close" /></button></header>
          <div className="groupsof">{groups.map(g => <Choices key={g.key} group={g} chosen={picked[g.key] ?? []} toggle={value => toggle(g.key, value)} />)}</div>
          <footer><button className="plain" disabled={!chosen.length} onClick={clear}>Clear all</button><button className="main" onClick={() => sheet.current!.close()}>{total === null ? 'Show' : `Show ${count(total, noun)}`}</button></footer>
        </div>
      </dialog>
    </div>
  )
}
