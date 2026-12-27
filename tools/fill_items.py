"""Fill missing item icons from the local Dofus install (read only, adds files only).

  python fill_items.py --check    compare with the icons already in site/ui/items
  python fill_items.py            write the missing icons

Optional: --picto <folder> when the Dofus Picto folder is somewhere else.
"""
import argparse
import json
import pathlib
import warnings

import numpy as np
import UnityPy
from PIL import Image

warnings.filterwarnings('ignore')
UnityPy.config.FALLBACK_UNITY_VERSION = '6000.3.16f1'

SITE = pathlib.Path(__file__).resolve().parent.parent / 'site'
TARGET = SITE / 'ui' / 'items'
PICTO = r'D:\dofus\Dofus-dofus3\Dofus_Data\StreamingAssets\Content\Picto'


def icons(picto, wanted):
    """Yield (name, image) for every wanted icon, 128 pixels wide like the site's own."""
    bundle = pathlib.Path(picto) / 'Items' / 'item_assets_2x.bundle'
    for obj in UnityPy.load(str(bundle)).objects:
        if obj.type.name == 'Texture2D' and obj.peek_name() in wanted:
            texture = obj.read()
            yield texture.m_Name, texture.image.convert('RGBA')


def check(picto):
    present = {p.stem for p in TARGET.glob('*.webp')}
    results = []
    for name, image in icons(picto, present):
        site = Image.open(TARGET / f'{name}.webp').convert('RGBA')
        if site.size != image.size:
            print(name, 'size differs', site.size, image.size)
            continue
        # Compare as seen: colours hidden under full transparency do not count.
        a, b = (np.asarray(i, dtype=float) for i in (site, image))
        a, b = (i[..., :3] * i[..., 3:] / 255 for i in (a, b))
        results.append((abs(a - b).mean(), name))
    results.sort(reverse=True)
    print(len(results), 'of', len(present), 'compared; mean difference out of 255:',
          round(sum(r[0] for r in results) / max(1, len(results)), 2))
    print('largest:', [(n, round(d, 2)) for d, n in results[:5]])


def fill(picto):
    items = json.loads((SITE / 'data' / 'items.json').read_text(encoding='utf-8'))
    wanted = {str(item['icon']) for item in items.values()}
    present = {p.stem for p in TARGET.glob('*.webp')}
    missing = wanted - present
    print(len(wanted), 'icons needed,', len(missing), 'missing', flush=True)
    TARGET.mkdir(parents=True, exist_ok=True)
    written = 0
    for name, image in icons(picto, missing):
        image.save(TARGET / f'{name}.webp', 'WEBP', quality=90)
        missing.discard(name)
        written += 1
        if written % 500 == 0:
            print(' ', written, 'written', flush=True)
    print(written, 'icons written,', len(missing), 'not found', sorted(missing)[:20])


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--check', action='store_true')
    parser.add_argument('--picto', default=PICTO)
    options = parser.parse_args()
    (check if options.check else fill)(options.picto)
