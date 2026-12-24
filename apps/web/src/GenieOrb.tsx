import { useEffect, useRef } from 'react'
import './genie-orb.css'

export function GenieOrb() {
  const ref = useRef<HTMLSpanElement>(null)

  useEffect(() => {
    const orb = ref.current!
    const body = orb.querySelector<HTMLElement>('.xb-orb-b')!
    const face = orb.querySelector<HTMLElement>('.xb-orb-f')!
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
      face.style.transform = `translate(${cx * 9}%, ${cy * 7}%)`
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
      <svg width="0" height="0" style={{ position: 'absolute' }}>
        <defs>
          <clipPath id="xb-rounded-hex" clipPathUnits="objectBoundingBox">
            <path d="M .42 .045 Q .5 0 .58 .045 L .91 .215 Q .98 .25 .98 .33 L .98 .67 Q .98 .75 .91 .785 L .58 .955 Q .5 1 .42 .955 L .09 .785 Q .02 .75 .02 .67 L .02 .33 Q .02 .25 .09 .215 Z" />
          </clipPath>
        </defs>
      </svg>
      <i className="xb-orb-sh" />
      <span className="xb-orb-b">
        <span className="xb-orb-f">
          <i className="xb-eye xb-e1" />
          <i className="xb-eye xb-e2" />
        </span>
      </span>
    </span>
  )
}
