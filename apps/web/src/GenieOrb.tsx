import { useEffect, useId, useRef } from 'react'
import orbSvg from './genie-orb.svg?raw'
import './genie-orb.css'

export function GenieOrb() {
  const ref = useRef<HTMLSpanElement>(null)
  // unique gradient ids, so several orbs on one page don't clash
  const id = 'xb' + useId().replace(/\W/g, '')
  const svg = orbSvg.replace(/(id="|url\(#)xb/g, `$1${id}`)

  useEffect(() => {
    const orb = ref.current!
    const body = orb.querySelector<HTMLElement>('.xb-orb-b')!
    const calm = matchMedia('(prefers-reduced-motion: reduce)').matches
    const clamp = (v: number) => Math.max(-1, Math.min(1, v))
    let tx = 0, ty = 0, cx = 0, cy = 0, last = 0, nextIdle = 0
    let raf = 0, blinkTimer = 0, openTimer = 0

    const blink = () => {
      orb.classList.add('blink')
      openTimer = window.setTimeout(() => orb.classList.remove('blink'), 110)
      blinkTimer = window.setTimeout(blink, 2400 + Math.random() * 2800)
    }
    blinkTimer = window.setTimeout(blink, 1500)

    const move = (e: PointerEvent) => {
      const r = orb.getBoundingClientRect()
      if (!r.width) return
      tx = clamp((e.clientX - (r.left + r.width / 2)) / 420)
      ty = clamp((e.clientY - (r.top + r.height / 2)) / 420)
      last = performance.now()
    }
    const leave = () => { tx = 0; ty = 0 }
    addEventListener('pointermove', move, { passive: true })
    document.documentElement.addEventListener('mouseleave', leave)

    const frame = (now: number) => {
      raf = requestAnimationFrame(frame)
      if (now - last > 3500 && now > nextIdle) {
        tx = Math.random() - 0.5
        ty = (Math.random() - 0.5) * 0.6
        nextIdle = now + 1600 + Math.random() * 1800
      }
      cx += (tx - cx) * 0.1
      cy += (ty - cy) * 0.1
      orb.querySelector('.xb-orb-f')?.setAttribute('transform', `translate(${cx * 36} ${cy * 22})`)
      if (!calm) body.style.transform = `rotateY(${cx * 9}deg) rotateX(${-cy * 8}deg)`
    }
    raf = requestAnimationFrame(frame)

    return () => {
      cancelAnimationFrame(raf)
      clearTimeout(blinkTimer)
      clearTimeout(openTimer)
      removeEventListener('pointermove', move)
      document.documentElement.removeEventListener('mouseleave', leave)
    }
  }, [])

  return (
    <span className="xb-orb" ref={ref} aria-hidden="true">
      <i className="xb-orb-sh" />
      <span className="xb-orb-b" dangerouslySetInnerHTML={{ __html: svg }} />
    </span>
  )
}
