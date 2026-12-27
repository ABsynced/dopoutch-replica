"""Build missing equipment looks from the local Dofus install (read only, adds files only).

  python fill_skins.py --check    compare with the equipment files taken from the site
  python fill_skins.py            build every look used by an item, then cosmetics

Stop it whenever you want: the next run continues where it stopped.
Not built: class-specific variants (skin-N-CLASS). Mask layers are skipped, and pieces that
follow a part inside another piece (the site's "anchors" and "nested") stay fixed.
"""
import argparse
import json
import pathlib
import re
import sys
import time

SITE = pathlib.Path(__file__).resolve().parent.parent / 'site'
LAB = r'D:\REA\eliotrope-lab-main\tools'
SKINS = r'D:\dofus\Dofus-dofus3\Dofus_Data\StreamingAssets\Content\Characters\Skins'


def convert(number):
    geo = A.Skin(number).geo
    symbols, parts = [], {}
    for name, part in geo.parts.items():
        indexes = []
        for chunk in part['skinChunks']:
            if chunk.get('maskState', 0) in (1, 3):
                continue
            start, count = chunk['startVertexIndex'], chunk['vertexCount']
            first, length = chunk['startIndexIndex'], chunk['indexCount']
            symbol = {
                'positions': [round(float(v), 2) for xy in geo.pos[start:start + count] for v in xy],
                'uvs': [round(float(v), 5) for u, w in geo.uv[start:start + count] for v in (u, 1 - w)],
                'indices': [int(v) for v in geo.tris[first:first + length]],
                'tint': 0xFFFFFF, 'texture': chunk['textureIndex']}
            slot = int(round(float(geo.z[start]))) if count else 0
            if slot > 0:
                symbol['gray'] = slot
            indexes.append(len(symbols))
            symbols.append(symbol)
        if indexes:
            parts[name] = indexes
    data = {'v': 2, 'textures': [f'gen-skin-{number}-{i}.webp' for i in range(len(geo.textures))],
            'symbols': symbols, 'parts': parts}
    if geo.empty:
        data['empty'] = sorted(geo.empty)
    return data, geo.textures


def wanted():
    items = json.loads((SITE / 'data/items.json').read_text(encoding='utf-8')).values()
    first = sorted({i['skin'] for i in items if i.get('skin')})
    manifest = json.loads((SITE / 'versions.json').read_text(encoding='utf-8'))
    manifest = manifest.get('files', manifest)
    found = (re.fullmatch(r'anim/skin-(\d+)\.json', n.lstrip('/')) for n in manifest)
    return first, sorted({int(m[1]) for m in found if m} - set(first))


def check():
    for path in sorted((SITE / 'anim').glob('skin-*.json')):
        site = json.loads(path.read_text(encoding='utf-8'))
        if site['textures'][0].startswith('gen-') or not path.stem[5:].isdigit():
            continue
        mine, _ = convert(path.stem[5:])
        same = {'parts': site['parts'] == mine['parts'],
                'empty': sorted(site.get('empty', [])) == mine.get('empty', []),
                'symbols': len(site['symbols']) == len(mine['symbols'])}
        for key, limit in (('positions', 0.011), ('uvs', 0.00002), ('indices', 0)):
            same[key] = all(len(a[key]) == len(b[key])
                            and all(abs(x - y) <= limit for x, y in zip(a[key], b[key]))
                            for a, b in zip(site['symbols'], mine['symbols']))
        print(path.stem, 'matches' if all(same.values()) else same)


def build(seconds):
    started, written, failures = time.time(), 0, []
    first, rest = wanted()
    have = {p.stem for p in (SITE / 'anim').glob('skin-*.json')}
    todo = [n for n in first + rest if f'skin-{n}' not in have]
    print(len(first), 'looks used by items,', len(rest), 'cosmetics,', len(todo), 'to build', flush=True)
    for done, number in enumerate(todo):
        if seconds and time.time() - started > seconds:
            print('time limit reached,', len(todo) - done, 'left: run again')
            break
        try:
            data, textures = convert(number)
            for name, image in zip(data['textures'], textures):
                for folder, divisor in (('anim-half', 2), ('anim-quarter', 4)):
                    size = (max(1, image.width // divisor), max(1, image.height // divisor))
                    image.resize(size).save(SITE / folder / name, 'WEBP', quality=90)
            # The json goes last, so a look that was interrupted is built again.
            (SITE / 'anim' / f'skin-{number}.json').write_text(
                json.dumps(data, separators=(',', ':')), encoding='utf-8')
            written += 1
            if written % 100 == 0:
                print(' ', written, 'written', flush=True)
        except Exception as error:  # keep going, report at the end
            failures.append(f'{number}: {type(error).__name__}: {error}')
    print(written, 'written,', len(failures), 'failures')
    for line in failures[:30]:
        print(' ', line)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--check', action='store_true')
    parser.add_argument('--lab', default=LAB, help='folder that holds anim_lib.py')
    parser.add_argument('--skins', default=SKINS, help='Dofus Characters/Skins folder')
    parser.add_argument('--seconds', type=int, default=0, help='stop after this long')
    options = parser.parse_args()
    sys.path.append(options.lab)
    import anim_lib as A
    A.skin_bundle_path = lambda n: str(pathlib.Path(options.skins) / f'skins_assets_skin_{n}.bundle')
    check() if options.check else build(options.seconds)
