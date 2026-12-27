"""Build missing pet animations from the local Dofus install (read only, adds files only).

  python fill_pets.py --check    test the converter on the monster files taken from the site
  python fill_pets.py            build the pets used by items, then the cosmetic ones

Stop it whenever you want: the next run continues where it stopped.
"""
import argparse
import collections
import json
import os
import pathlib
import re
import sys
import time

SITE = pathlib.Path(__file__).resolve().parent.parent / 'site'


def convert(number):
    """Monster layout, plus the owner's colours, minus the white textures nothing uses."""
    data, textures = M.convert(str(number))
    bone = A.BoneBundle(str(number))
    half = len(textures) // 2
    # Colour slot of each piece, in the same order convert_fx creates them.
    slots = []
    for graphic in bone.graphics:
        part = bone.geo.parts.get(graphic)
        for chunk in part['skinChunks'] if part else []:
            slots.append(int(round(float(bone.geo.z[chunk['startVertexIndex']])))
                         if chunk['vertexCount'] else 0)
    for symbol, slot in zip(data['symbols'], slots):
        if slot > 0:
            symbol['gray'] = slot
    base = len(data['parts']) // 2
    used = {e[0] for c in data['clips'].values() for f in c['frames'] for e in f}
    if all(index < base for index in used):
        data['parts'] = data['parts'][:base]
        data['symbols'] = data['symbols'][:len(slots)]
        textures = textures[:half]
    data['textures'] = [f'gen-pet-{number}-{i}.webp' for i in range(len(textures))]
    return data, textures


def check():
    totals = collections.Counter()
    for path in sorted((SITE / 'anim').glob('monster-*.json')):
        site = json.loads(path.read_text(encoding='utf-8'))
        if site['textures'][0].startswith('gen-') or not path.stem[8:].isdigit():
            continue
        mine, _ = convert(path.stem[8:])
        totals['files'] += 1
        totals['has every animation'] += set(site['clips']) <= set(mine['clips'])
        totals['same colour slots'] += ({s.get('gray', 0) for s in site['symbols']}
                                        == {s.get('gray', 0) for s in mine['symbols']})
        for name, clip in site['clips'].items():
            other = mine['clips'].get(name, {'frames': []})['frames']
            totals['clips with other length'] += len(clip['frames']) != len(other)
            for want, got in zip(clip['frames'], other):
                totals['frames'] += 1
                if len(want) != len(got):
                    totals['frames with other layer count'] += 1
                    continue
                for a, b in zip(want, got):
                    totals['layers'] += 1
                    totals['wrong position'] += any(abs(x - y) > 0.02 for x, y in zip(a[2:8], b[2:8]))
                    totals['wrong opacity'] += abs(a[1] - b[1]) > 2
    print(dict(totals))


def wanted():
    items = json.loads((SITE / 'data/items.json').read_text(encoding='utf-8')).values()
    first = sorted({i['pet'] for i in items if i.get('pet')})
    manifest = json.loads((SITE / 'versions.json').read_text(encoding='utf-8'))
    manifest = manifest.get('files', manifest)
    found = (re.fullmatch(r'anim/pet-(\d+)\.json', n.lstrip('/')) for n in manifest)
    return first, sorted({int(m[1]) for m in found if m} - set(first))


def build(seconds, share, shares):
    started, written, failures = time.time(), 0, []
    first, rest = wanted()
    todo = [n for n in first + rest if not (SITE / f'anim/pet-{n}.json').exists()][share::shares]
    print(len(first), 'item pets,', len(rest), 'cosmetic pets,', len(todo), 'to build', flush=True)
    for done, number in enumerate(todo):
        if seconds and time.time() - started > seconds:
            print('time limit reached,', len(todo) - done, 'left: run again')
            break
        if not os.path.exists(A.bone_bundle_path(number)):
            failures.append(f'{number}: not in this Dofus install')
            continue
        try:
            data, textures = convert(number)
            for name, image in zip(data['textures'], textures):
                for folder, divisor in (('anim-half', 2), ('anim-quarter', 4)):
                    size = (max(1, image.width // divisor), max(1, image.height // divisor))
                    image.resize(size).save(SITE / folder / name, 'WEBP', quality=90)
            (SITE / f'anim/pet-{number}.json').write_text(
                json.dumps(data, separators=(',', ':')), encoding='utf-8')
            written += 1
        except Exception as error:  # keep going, report at the end
            failures.append(f'{number}: {type(error).__name__}: {error}')
    print(written, 'written,', len(failures), 'failures')
    for line in failures[:30]:
        print(' ', line)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--check', action='store_true')
    parser.add_argument('--lab', default=r'D:\REA\eliotrope-lab-main\tools')
    parser.add_argument('--bones', help='Dofus Characters/Bones folder, when it is elsewhere')
    parser.add_argument('--seconds', type=int, default=0, help='stop after this long')
    parser.add_argument('--share', default='0/1', help='0/2 and 1/2 split the work over two windows')
    options = parser.parse_args()
    sys.path.append(options.lab)
    import anim_lib as A
    if options.bones:
        A.bone_bundle_path = lambda n: os.path.join(options.bones, f'bones_assets_bone_{n}.bundle')
    import convert_monster as M
    share = [int(v) for v in options.share.split('/')]
    check() if options.check else build(options.seconds, *share)
