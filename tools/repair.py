"""Repair animation files that came from the site without all of their textures.

  python repair.py

- quarter texture missing, half present: make the quarter one from the half one
- half texture missing, effect file: convert the effect again from the local install,
  keeping the original json in tools/replaced/
Anything else is reported.
"""
import json
import shutil

from PIL import Image

import convert_fx

SITE = convert_fx.SITE
REPLACED = SITE.parent / 'tools' / 'replaced'


def main():
    quarters, converted, left = 0, 0, []
    for path in sorted((SITE / 'anim').glob('*.json')):
        data = json.loads(path.read_text(encoding='utf-8'))
        textures = data.get('textures', []) if isinstance(data, dict) else []
        if not all(isinstance(t, str) for t in textures):
            continue
        if any(not (SITE / 'anim-half' / t).exists() for t in textures):
            number = path.stem[3:]
            if path.stem.startswith('fx-') and number.isdigit():
                REPLACED.mkdir(exist_ok=True)
                backup = REPLACED / path.name
                shutil.move(path, backup)
                convert_fx.write([number])
                if path.exists():
                    converted += 1
                else:
                    shutil.move(backup, path)
                    left.append(path.stem)
            else:
                left.append(path.stem)
            continue
        for name in textures:
            target = SITE / 'anim-quarter' / name
            if not target.exists():
                image = Image.open(SITE / 'anim-half' / name)
                size = (max(1, image.width // 2), max(1, image.height // 2))
                image.resize(size).save(target, 'WEBP', quality=90)
                quarters += 1
    print(quarters, 'quarter textures made,', converted, 'effects converted again,',
          len(left), 'still incomplete')
    print(left)


if __name__ == '__main__':
    main()
