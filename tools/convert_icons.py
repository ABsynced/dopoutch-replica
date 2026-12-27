"""Export one class's spell icons from the local Dofus install and fill its English data.

  python convert_icons.py <breed id>
"""
import json
import pathlib
import shutil
import sys

import UnityPy

from convert_fx import A, SITE

PICTOS = pathlib.Path(A.GAME) / 'Picto' / 'Spells'


def main(breed):
    data = SITE / f'data/game-{breed}.json'
    wanted = {str(s['iconId']) for s in json.loads(data.read_text(encoding='utf-8'))['spells'].values()
              if s.get('iconId')}
    target = SITE / 'ui/spells/2x'
    target.mkdir(parents=True, exist_ok=True)
    wanted = {i for i in wanted if not (target / f'{i}.png').exists()}
    written = 0
    for bundle in PICTOS.glob('*.bundle'):
        for obj in UnityPy.load(str(bundle)).objects:
            if obj.type.name != 'Sprite':
                continue
            sprite = obj.read()
            number = sprite.m_Name.rsplit('_', 1)[-1]
            if number in wanted:
                sprite.image.save(target / f'{number}.png')
                wanted.discard(number)
                written += 1
    print(written, 'icons written,', len(wanted), 'not found')
    # No English or Spanish data for this class: show the French one.
    for language in ('en', 'es'):
        copy = SITE / language / 'data' / f'game-{breed}.json'
        if not copy.exists():
            copy.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(data, copy)
            print(language, 'uses the French spell data')


if __name__ == '__main__':
    main(sys.argv[1])
