export type Lang = 'en-IN' | 'hi-IN'
type Dish = { name: string, price: string | number }

export function pickVoice(lang: Lang) {
  const all = window.speechSynthesis.getVoices()
  const male = (voice: SpeechSynthesisVoice) =>
    /\bmale\b|prabhat|madhur|ravi|hemant|rishi|daniel|david/i.test(voice.name)
  const same = all.filter(voice => voice.lang.replace('_', '-') === lang)
  const english = all.filter(voice => voice.lang.startsWith('en'))
  return same.find(male) ?? (lang === 'en-IN' ? english.find(male) : undefined) ?? same[0]
}

const plain = (value: string) => value.toLowerCase()
  .replace(/[^a-z0-9 ]/g, ' ').replace(/\s+/g, ' ').trim()

function distance(a: string, b: string) {
  let row = Array.from({ length: b.length + 1 }, (_, i) => i)
  for (let i = 1; i <= a.length; i++) {
    const next = [i]
    for (let j = 1; j <= b.length; j++)
      next[j] = Math.min(next[j - 1] + 1, row[j] + 1,
        row[j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1))
    row = next
  }
  return row[b.length]
}

export function fixDish(heard: string, names: string[]) {
  const said = plain(heard), words = said.split(' ')
  if (names.some(name => plain(name) === said)) return heard
  if (words.length === 1 && words[0] === 'chicken') {
    const chikki = names.filter(name => plain(name).split(' ').includes('chikki'))
    const chickenIsShown = names.some(name => plain(name).split(' ').includes('chicken'))
    if (chikki.length && !chickenIsShown) return chikki.length === 1 ? chikki[0] : 'chikki'
  }
  if (words.length < 2) return heard
  let best = heard, score = 0.75
  for (const name of names) {
    const other = plain(name), parts = other.split(' ')
    if (parts.length !== words.length || parts.some((part, i) => part[0] !== words[i][0])) continue
    const match = 1 - distance(said, other) / Math.max(said.length, other.length)
    if (match > score) { best = name; score = match }
  }
  return best
}

export function spokenReply(text: string, dishes: Dish[], lang: Lang) {
  const hindi = lang === 'hi-IN'
  const lowerText = text.toLowerCase()
  const named = dishes.filter(dish => lowerText.includes(dish.name.toLowerCase()))
  if (named.length > 1) {
    const top = named.slice(0, 3)
      .map(dish => `${dish.name.replace(/[()]/g, '')}, ${Number(dish.price).toLocaleString('en-IN', { maximumFractionDigits: 2 })} ${hindi ? 'रुपये' : 'rupees'}`)
      .join('. ')
    return hindi ? `${named.length} विकल्प मिले हैं। ${top}। कौन सा चाहिए?`
      : `I found ${named.length} options. ${top}. Which one would you like?`
  }
  const sentences = text.replace(/\n+/g, '. ').match(/[^.?!।]+[.?!।]*/g)
    ?.map(sentence => sentence.trim()).filter(sentence => sentence.length > 2) ?? []
  if (sentences.length <= 2) return sentences.join(' ')
  return `${sentences[0]} ${sentences[sentences.length - 1]}`
}
