"""Fill missing interface images from the local Dofus install (read only, adds files only).

  python fill_images.py

Takes the missing list from site/versions.json and matches file names to sprite names.
"""
import json

import UnityPy

from convert_fx import A, SITE  # also configures UnityPy through anim_lib

import pathlib

PICTO = pathlib.Path(A.GAME) / 'Picto'


def sprites(pattern):
    for bundle in sorted(PICTO.glob(pattern)):
        for obj in UnityPy.load(str(bundle)).objects:
            if obj.type.name == 'Sprite':
                yield obj.read()


def main():
    manifest = json.loads((SITE / 'versions.json').read_text(encoding='utf-8'))
    manifest = manifest.get('files', manifest)
    missing = {n.lstrip('/') for n in manifest}
    missing = {n for n in missing if n.startswith('ui/') and n.endswith(('.png', '.webp'))
               and not (SITE / n).exists()}
    total = len(missing)

    def save(path, sprite):
        if path in missing:
            target = SITE / path
            target.parent.mkdir(parents=True, exist_ok=True)
            sprite.image.save(target)
            missing.discard(path)

    # Spell icons, one bundle per size.
    for size in ('1x', '2x'):
        for sprite in sprites(f'Spells/spell_assets_{size}.bundle'):
            save(f'ui/spells/{size}/{sprite.m_Name.rsplit("_", 1)[-1]}.png', sprite)
    # Monster portraits.
    for sprite in sprites('Monsters/monster_assets_2x.bundle'):
        save(f'ui/portraits/{sprite.m_Name}.webp', sprite)
    # Everything else: same file name as the sprite, in any folder of the site.
    by_stem = {}
    for path in missing:
        if not path.startswith(('ui/spells/', 'ui/portraits/', 'ui/faces/')):
            by_stem.setdefault(path.rsplit('/', 1)[-1].rsplit('.', 1)[0], []).append(path)
    for pattern in ('Spells/spellstate*.bundle', 'UI/*.bundle'):
        for sprite in sprites(pattern):
            for path in by_stem.get(sprite.m_Name, []):
                save(path, sprite)

    print(total - len(missing), 'images written,', len(missing), 'not found')
    left = {}
    for path in missing:
        folder = path.rsplit('/', 1)[0]
        left[folder] = left.get(folder, 0) + 1
    print(left)


if __name__ == '__main__':
    main()
