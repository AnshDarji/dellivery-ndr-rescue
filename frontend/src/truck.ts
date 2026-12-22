/** Brings one drawn truck to life: its wheels turn, it leans, and wind lines show when it is fast. */
export function truck(van: SVGElement) {
  const wheels = van.querySelectorAll('.wheel')
  let rolled = 0, speed = 0, frame = 0

  function roll(pixels: number) {
    rolled += pixels
    wheels.forEach(w => w.setAttribute('transform', `rotate(${rolled * 3 % 360})`))
  }
  /** After each push the truck slows down again, then the loop ends by itself. */
  function settle() {
    speed *= .9
    const rush = Math.max(-1, Math.min(1, speed / 60)), calm = Math.abs(rush) < .04
    van.style.setProperty('--rush', calm ? '0' : Math.abs(rush).toFixed(2))
    van.style.setProperty('--lean', calm ? '0deg' : `${(-4 * rush).toFixed(2)}deg`)
    frame = calm ? 0 : requestAnimationFrame(settle)
  }
  return {
    roll,
    /** The visitor scrolled: down drives forward, up drives back. */
    push(pixels: number) { roll(pixels * .8); speed += pixels * .5; frame ||= requestAnimationFrame(settle) },
    stop() { cancelAnimationFrame(frame) },
  }
}

export const stillness = () => matchMedia('(prefers-reduced-motion: reduce)').matches
