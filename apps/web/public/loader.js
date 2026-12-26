(function () {
  var loader = document.getElementById('loader')
  if (!loader) return
  var ring = document.getElementById('ld-ring')
  var num = document.getElementById('ld-num')
  var bar = document.getElementById('ld-bar')

  var base = '/assets/landing/'
  var images = ['/assets/twiggy-logo.png', base + 'burger-hero.webp', base + 'pizza-hero.webp']
    .concat(['food', 'grocery', 'restaurant-1', 'north-indian', 'south-indian', 'biryani',
      'pizza', 'burger', 'chinese', 'dessert', 'street-food'].map(function (n) { return base + n + '.jpg' }))

  var total = images.length + 2 // images + fonts + page load
  var loaded = 0, shown = 0, start = Date.now()
  var keep = []

  function tick() { loaded++ }

  images.forEach(function (src) {
    var img = new Image()
    img.onload = img.onerror = tick
    img.src = src
    keep.push(img)
  })
  if (document.fonts) document.fonts.ready.then(tick)
  else tick()
  if (document.readyState === 'complete') tick()
  else addEventListener('load', tick)

  document.documentElement.style.overflow = 'hidden'

  var timer = setInterval(function () {
    var late = Date.now() - start > 8000 // never trap the visitor
    var target = late ? 100 : (loaded / total) * 100
    shown = Math.min(target, shown + 4)
    var value = Math.round(shown)
    num.textContent = value + '%'
    bar.value = value
    ring.setAttribute('stroke-dashoffset', 100 - value)
    if (value >= 100 && Date.now() - start > 1200) {
      clearInterval(timer)
      setTimeout(function () {
        loader.classList.add('done')
        document.documentElement.style.overflow = ''
        setTimeout(function () { loader.remove() }, 800)
      }, 200)
    }
  }, 40)
})()
