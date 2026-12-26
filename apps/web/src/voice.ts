// Hands-free voice mode: listen → send → speak → listen again.
import { useEffect, useRef, useState } from 'react'
import { pickVoice, type Lang } from './speech'

const w = window as any
const Speech = w.SpeechRecognition || w.webkitSpeechRecognition
const MAX_SILENT = 3  // Quiet turns in a row before voice mode switches itself off.
const EXIT = /^(stop listening|goodbye|bye|exit voice)$/
const ERRORS: Record<string, string> = {
  'not-allowed': 'Microphone access is blocked. Allow it in your browser settings and try again.',
  'service-not-allowed': 'This browser does not allow voice input. You can still type.',
  'audio-capture': 'No microphone was found.',
  network: 'Voice input needs an internet connection and a supported browser.',
}

export type VoiceState = 'off' | 'listening' | 'thinking' | 'speaking'

// Keep spoken replies short: the full list stays on screen.
function speakable(text: string) {
  const lines = text.replace(/\[([^\]]+)\]\([^)]+\)/g, '$1').replace(/[*_`#>]/g, '')
    .replace(/₹\s?([\d,.]*\d)/g, '$1 rupees')
    .split('\n').map(l => l.replace(/^\s*[-•]\s*/, '').trim()).filter(Boolean)
  const short = lines.slice(0, 4).join('. ')
  return lines.length > 4 ? `${short}. More options are on your screen.` : short
}

export function useVoice(onHeard: (said: string) => void, onInterim: (words: string) => void) {
  const [state, setState] = useState<VoiceState>('off')
  const [error, setError] = useState('')
  const [lang, setLang] = useState<Lang>(() => localStorage.getItem('tg_lang') === 'hi-IN' ? 'hi-IN' : 'en-IN')
  const langRef = useRef(lang)
  langRef.current = lang
  const on = useRef(false), rec = useRef<any>(null), turn = useRef(0)
  const timer = useRef(0), silent = useRef(0)
  // Speech callbacks outlive a render, so they always read the newest handlers.
  const handlers = useRef({ onHeard, onInterim })
  handlers.current = { onHeard, onInterim }

  const quiet = () => {
    turn.current += 1  // Anything still pending from an older turn is ignored.
    clearInterval(timer.current)
    rec.current?.abort(); rec.current = null
    window.speechSynthesis?.cancel()
  }
  const stop = () => { on.current = false; quiet(); setState('off') }
  const switchLang = () => {
    const next: Lang = lang === 'en-IN' ? 'hi-IN' : 'en-IN'
    const wasOn = on.current
    on.current = false
    quiet()
    langRef.current = next
    localStorage.setItem('tg_lang', next)
    setLang(next)
    setError('')
    if (wasOn) { on.current = true; listen() }
    else setState('off')
  }

  const listen = () => {
    if (!on.current) return
    quiet()
    const r = new Speech()
    let heard = '', failed = ''
    r.lang = langRef.current
    r.interimResults = true
    r.onresult = (e: any) => {
      if (rec.current !== r) return
      heard = Array.from(e.results, (x: any) => x[0].transcript).join('').trim().slice(0, 2000)
      handlers.current.onInterim(heard)
    }
    r.onerror = (e: any) => { failed = e.error }
    r.onend = () => {
      if (rec.current !== r || !on.current) return
      rec.current = null
      if (failed && failed !== 'no-speech' && failed !== 'aborted') {
        stop(); setError(ERRORS[failed] ?? 'Voice input failed. Please try again.')
      } else if (!heard) {
        silent.current += 1
        if (silent.current < MAX_SILENT) listen()
        else stop()
      } else {
        silent.current = 0
        handlers.current.onInterim('')
        if (EXIT.test(heard.toLowerCase().replace(/[.!]/g, ''))) stop()
        else { setState('thinking'); handlers.current.onHeard(heard) }
      }
    }
    try { r.start(); rec.current = r; setState('listening') }
    catch { stop(); setError('Voice input could not start. Please try again.') }
  }

  const speak = (text: string) => {
    if (!on.current) return
    quiet()
    const synth = window.speechSynthesis, words = speakable(text)
    if (!synth || !words) return listen()
    const id = turn.current
    const said = new SpeechSynthesisUtterance(words)
    said.lang = langRef.current
    const chosen = pickVoice(langRef.current)
    if (chosen) said.voice = chosen
    said.pitch = 0.8
    said.rate = 1
    let idle = 0, ticks = 0
    const next = () => { if (turn.current === id) listen() }
    said.onend = next
    said.onerror = next
    setState('speaking')
    synth.speak(said)
    // Some browsers never fire "end". Move on only once the voice is really silent.
    timer.current = window.setInterval(() => {
      ticks += 1
      idle = synth.speaking || synth.pending ? 0 : idle + 1
      if (idle >= 3 || ticks >= 60) next()
    }, 500)
  }

  // Tap: start. Tap while Genie is talking: interrupt and speak. Otherwise: stop.
  const toggle = () => {
    if (on.current && state !== 'speaking') return stop()
    setError('')
    window.speechSynthesis?.getVoices()
    if (!on.current) {
      window.speechSynthesis?.speak(new SpeechSynthesisUtterance(''))  // Unlocks iOS audio.
    }
    on.current = true
    silent.current = 0
    listen()
  }

  // Call before every request, including button clicks, so the mic is closed meanwhile.
  const hold = () => { if (on.current) { quiet(); setState('thinking') } }

  useEffect(() => {
    const hidden = () => { if (document.hidden) stop() }
    document.addEventListener('visibilitychange', hidden)
    return () => { document.removeEventListener('visibilitychange', hidden); on.current = false; quiet() }
  }, [])

  return {
    supported: Boolean(Speech), lang, switchLang, state, error, toggle, stop, speak, hold,
    clearError: () => setError(''),
  }
}
