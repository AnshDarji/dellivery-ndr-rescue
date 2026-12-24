import { useEffect, useRef } from 'react'
import { stillness } from './truck'

/** Marks every box once it comes into view, so motion.css can draw what is in it. Nothing moves for people who asked their device for less motion. */
export function watchBoxes(root: HTMLElement) {
  if (stillness()) return
  document.documentElement.classList.add('moves')
  const eye = new IntersectionObserver(boxes => boxes.forEach(b => { if (b.isIntersecting) { b.target.setAttribute('data-seen', ''); eye.unobserve(b.target) } }), { threshold: .12 })
  const look = () => root.querySelectorAll('.box:not([data-watched]), .preview:not([data-watched]), .facts:not([data-watched])').forEach(b => { b.setAttribute('data-watched', ''); eye.observe(b) })
  new MutationObserver(look).observe(root, { childList: true, subtree: true })
}

/** Counts up to the first number in a text, "₹2,100" or "300 of 300", when it comes into view. Later it counts on from there. */
export function Count({ children: text }: { children: string }) {
  const el = useRef<HTMLSpanElement>(null), last = useRef(0)
  useEffect(() => {
    const found = text.match(/\d[\d,]*(?:\.(\d+))?/), goal = found ? Number(found[0].replaceAll(',', '')) : 0, from = last.current, digits = found?.[1]?.length ?? 0
    last.current = goal
    if (!found || stillness() || Math.abs(goal - from) < 3) return
    let frame = 0
    const eye = new IntersectionObserver(([e]) => {
      if (!e.isIntersecting) return
      eye.disconnect()
      const start = performance.now()
      const step = (now: number) => {
        const part = Math.min(1, (now - start) / 800), n = from + (goal - from) * (1 - (1 - part) ** 3)
        el.current!.textContent = part === 1 ? text : text.replace(found[0], n.toLocaleString('en-IN', { minimumFractionDigits: digits, maximumFractionDigits: digits }))
        if (part < 1) frame = requestAnimationFrame(step)
      }
      frame = requestAnimationFrame(step)
    })
    eye.observe(el.current!)
    return () => { eye.disconnect(); cancelAnimationFrame(frame); if (el.current) el.current.textContent = text }
  }, [text])
  return <span ref={el}>{text}</span>
}

/** Line drawings lean towards the mouse. For the four pictures of "How it works". */
export function leanToMouse(e: { currentTarget: HTMLElement; clientX: number; clientY: number }) {
  for (const svg of e.currentTarget.querySelectorAll('svg')) {
    const r = svg.getBoundingClientRect(), far = (d: number) => Math.max(-1, Math.min(1, d / 320))
    svg.style.setProperty('--x', far(e.clientX - r.x - r.width / 2).toFixed(2))
    svg.style.setProperty('--y', far(e.clientY - r.y - r.height / 2).toFixed(2))
  }
}
