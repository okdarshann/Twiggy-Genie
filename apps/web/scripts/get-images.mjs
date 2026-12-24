import { mkdir, readFile, writeFile } from 'node:fs/promises'

// picture name on your site -> Wikipedia article to take the photo from
const PICS = {
  hero: 'Thali', food: 'Butter chicken', grocery: 'Grocery store', app: 'Tiffin carrier',
  'north-indian': 'Chole bhature', 'south-indian': 'Dosa (food)', biryani: 'Biryani', pizza: 'Pizza',
  burger: 'Hamburger', chinese: 'Chow mein', dessert: 'Gulab jamun', 'street-food': 'Panipuri',
  vegetables: 'Vegetable', fruits: 'Fruit', 'dairy-and-eggs': 'Dairy product', 'rice-and-atta': 'Rice',
  masalas: 'Spice', snacks: 'Bombay mix',
  'restaurant-1': 'Restaurant', 'restaurant-2': 'Dhaba', 'restaurant-3': 'Coffeehouse', 'restaurant-4': 'Buffet',
}
const OUT = new URL('../public/assets/landing/', import.meta.url)
const HEADERS = { 'User-Agent': 'TwiggyGenieLanding/1.0 (https://github.com/okdarshann/Twiggy-Genie)' }
const delay = ms => new Promise(resolve => setTimeout(resolve, ms))

async function get(url) {
  for (let attempt = 0; attempt < 4; attempt++) {
    await delay(1000)
    const r = await fetch(url, { headers: HEADERS })
    if (r.ok) return r
    if (r.status !== 429 || attempt === 3) throw Error(`HTTP ${r.status} for ${url}`)
    const retryAfter = Number(r.headers.get('retry-after'))
    const wait = Number.isFinite(retryAfter) && retryAfter > 0
      ? retryAfter * 1000
      : 2000 * 2 ** attempt
    await r.body?.cancel()
    await delay(wait)
  }
  throw Error(`Request retries exhausted for ${url}`)
}
async function query(params) {
  const url = 'https://en.wikipedia.org/w/api.php?' + new URLSearchParams({ action: 'query', format: 'json', formatversion: '2', ...params })
  return (await (await get(url)).json()).query.pages[0]
}

await mkdir(OUT, { recursive: true })
const creditFile = new URL('CREDITS.txt', OUT)
let previousCredits = []
try {
  previousCredits = (await readFile(creditFile, 'utf8')).split(/\r?\n/).filter(Boolean)
} catch (error) {
  if (error.code !== 'ENOENT') throw error
}
const credits = new Map(previousCredits.map(line => [line.split(' | ', 1)[0].replace(/\.jpg$/, ''), line]))
const saved = new Set()
for (const [name, title] of Object.entries(PICS)) {
  try {
    const page = await query({ titles: title, redirects: '1', prop: 'pageimages', piprop: 'thumbnail|name', pithumbsize: '960', pilicense: 'free' })
    if (!page.thumbnail) throw Error('no free photo on that article')
    const file = await query({ titles: 'File:' + page.pageimage, prop: 'imageinfo', iiprop: 'url|extmetadata' })
    const info = file.imageinfo[0], meta = info.extmetadata
    const image = await get(page.thumbnail.source)
    await writeFile(new URL(name + '.jpg', OUT), Buffer.from(await image.arrayBuffer()))
    const author = (meta.Artist?.value ?? 'Unknown').replace(/<[^>]*>/g, '').trim()
    credits.set(name, `${name}.jpg | ${author} | ${meta.LicenseShortName?.value ?? 'see source'} | ${info.descriptionurl}`)
    saved.add(name)
    console.log('saved', name)
  } catch (error) {
    console.log('FAILED', name, '-', error.message)
  }
}
await writeFile(creditFile, [...credits.values()].join('\n') + '\n')
console.log(`${saved.size} of ${Object.keys(PICS).length} pictures saved; ${credits.size} credits retained`)
