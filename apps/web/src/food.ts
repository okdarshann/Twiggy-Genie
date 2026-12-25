const RULES: [RegExp, string][] = [
  [/manchurian|noodles|schezwan|fried rice|kung pao|chilli|dragon/, 'chinese'],
  [/vada pav|pav|puri|dabeli|roll|chaat|tadka/, 'street-food'],
  [/brownie|custard|jamun|rasmalai|chikki|sweet/, 'dessert'],
  [/dosa|idli|vada|upma|lemon rice|tiffin/, 'south-indian'],
  [/biryani|jeera rice/, 'biryani'],
  [/salad|quinoa|sprouts|khichdi|green/, 'vegetables'],
  [/pizza/, 'pizza'],
  [/burger|grill/, 'burger'],
  [/paneer|dal|chole|paratha|chicken|rogan|thali|masala|desi|royal|spice|urban/, 'north-indian'],
]

export function photo(name: string) {
  const base = name.toLowerCase().replace(/\s*\(.*?\)|\s+\d+$/g, '').trim()
  const fallback = RULES.find(([rule]) => rule.test(base))?.[1] ?? 'food'
  const own = `/assets/food/${base.replace(/ /g, '-')}.jpg`
  return { backgroundImage: `url("${own}"), url("/assets/landing/${fallback}.jpg")` }
}
