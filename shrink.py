from pathlib import Path
from PIL import Image

folder = Path('apps/web/public/assets/landing')
for name in ('burger-hero', 'pizza-hero'):
    im = Image.open(folder / f'{name}.png')
    im.thumbnail((640, 640))
    im.save(folder / f'{name}.webp', quality=82)
for path in folder.glob('*.jpg'):
    im = Image.open(path)
    im.thumbnail((720, 720))
    im.save(path, quality=75, optimize=True, progressive=True)
