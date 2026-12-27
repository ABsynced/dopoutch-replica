"""Add a class the site does not have, from the local Dofus install (read only).

  python add_class.py 21

Originals of the two list files it changes are kept in tools/replaced/.
"""
import json
import pathlib
import re
import shutil
import sys

import UnityPy

import convert_breed
import convert_class_data as D
import convert_fx as C
import fill_images

SITE = C.SITE
REPLACED = SITE.parent / 'tools' / 'replaced'


def keep_original(path):
    REPLACED.mkdir(exist_ok=True)
    copy = REPLACED / ('-'.join(path.relative_to(SITE).parts))
    if not copy.exists():
        shutil.copyfile(path, copy)


def register(breed):
    """Add the class to breeds.json (each language) and appearances.json."""
    data = D.raw('breeds')[breed]
    scales = [int(data[k].strip('{}').split('|')[3]) / 100 for k in ('maleLook', 'femaleLook')]
    for language in D.LANGUAGES:
        path = SITE / ('data/breeds.json' if language == 'fr' else f'{language}/data/breeds.json')
        breeds = json.loads(path.read_text(encoding='utf-8'))
        if any(b['id'] == breed for b in breeds):
            continue
        keep_original(path)
        name = D.I18n(f'{D.CONTENT}/I18n/{language}.bin').get(data['shortNameId'])
        breeds.append({'id': breed, 'name': name, 'playerScale': scales[0],
                       'colors': data['maleColors']})
        path.write_text(json.dumps(breeds, ensure_ascii=False, separators=(',', ':')),
                        encoding='utf-8')

    def looks(name):
        found = [v for v in D.raw(name).values() if v['breed'] == breed]
        return [sorted((v for v in found if v['gender'] == g), key=lambda v: v['order'])
                for g in (0, 1)]

    path = SITE / 'data/appearances.json'
    appearances = json.loads(path.read_text(encoding='utf-8'))
    if str(breed) not in appearances:
        keep_original(path)
        appearances[str(breed)] = {
            'femaleBody': int(data['femaleLook'].strip('{}').split('|')[1]),
            'femaleColors': data['femaleColors'], 'scales': scales,
            'heads': [[[h['id'], int(h['skins']), h['assetId']] for h in g] for g in looks('heads')],
            'bodies': [[[b['id'], int(b['skins']), 'De base' if b['label'] == 'base' else b['label']]
                        for b in g] for g in looks('bodies')]}
        path.write_text(json.dumps(appearances, ensure_ascii=False, separators=(',', ':')),
                        encoding='utf-8')


def images(breed):
    wanted = {('symbol_%d' % breed, 128): SITE / f'ui/breeds/{breed}.png',
              ('logo_%d' % breed, 360): SITE / f'ui/client/logo_transparent_{breed}.png'}
    for bundle in (pathlib.Path(D.CONTENT) / 'Picto' / 'UI').glob('class_assets_.bundle'):
        for obj in UnityPy.load(str(bundle)).objects:
            if obj.type.name == 'Sprite':
                sprite = obj.read()
                target = wanted.get((sprite.m_Name, int(sprite.m_Rect.width)))
                if target and not target.exists():
                    sprite.image.save(target)
    # Spell icons are found through the site's file list, which lacks this class: ask by name.
    data = json.loads((SITE / f'data/game-{breed}.json').read_text(encoding='utf-8'))
    icons = {str(s['iconId']) for s in data['spells'].values() if s['iconId']}
    for size in ('1x', '2x'):
        missing = {i for i in icons if not (SITE / f'ui/spells/{size}/{i}.png').exists()}
        for sprite in fill_images.sprites(f'Spells/spell_assets_{size}.bundle'):
            number = sprite.m_Name.rsplit('_', 1)[-1]
            if number in missing:
                sprite.image.save(SITE / f'ui/spells/{size}/{number}.png')
    states = {s['icon'] for s in data['states'].values() if s.get('icon')}
    states = {i for i in states if not (SITE / f'ui/states/{i}.png').exists()}
    for sprite in fill_images.sprites('Spells/spellstate*.bundle'):
        if sprite.m_Name in states:
            sprite.image.save(SITE / f'ui/states/{sprite.m_Name}.png')


def animations(breed):
    output = SITE / f'anim/breed-{breed}.json'
    convert_breed.main(str(breed), str(output), f'gen-breed-{breed}')
    data = json.loads(output.read_text(encoding='utf-8'))
    poses = json.loads((SITE / 'anim/pose-breed-6.json').read_text())['clips']
    names = {n.replace('6a', f'{breed}a') for n in poses} | set(poses)
    data['clips'] = {n: c for n, c in data['clips'].items() if n in names}
    (SITE / f'anim/pose-breed-{breed}.json').write_text(
        json.dumps(data, separators=(',', ':')), encoding='utf-8')
    print('pose clips', list(data['clips']))
    text = (SITE / f'data/game-{breed}.json').read_text(encoding='utf-8')
    effects = sorted(set(re.findall(r'gfxId\\+":(\d+)', text)), key=int)
    effects = [e for e in effects if not (SITE / f'anim/fx-{e}.json').exists()]
    print(len(effects), 'effects to convert')
    for number in effects:
        try:
            C.write([number])
        except Exception as error:  # one broken effect must not stop the others
            print(number, 'failed:', type(error).__name__, error)


def main(breed):
    D.build(breed)
    register(breed)
    animations(breed)
    images(breed)


if __name__ == '__main__':
    main(int(sys.argv[1]))
