"""Build DoPoutch monster and summon files from the local Dofus install (read only).

  python convert_monster.py --check      compare with the monster files taken from the site
  python convert_monster.py --missing    build every monster the site lists and we lack

Same layout as effect files. The one difference: a colour add is merged into the tint of
the part itself, instead of being drawn as a second additive layer.
"""
import collections
import json
import re
import shutil
import sys

import convert_fx as C

SITE = C.SITE


def layers(state, silhouette):
    """One layer per node; the white silhouette only when the texture is multiplied away."""
    mul = [C.A.s8(v) for v in state.mul] if state.mul else None
    add = [C.A.s8(v) for v in state.add] if state.add else [0, 0, 0, 0]
    if any(v > 0 for v in add[:3]) and mul and not any(mul[:3]):
        return effect_layers(state, silhouette)
    alpha = max(0, min(255, (mul[3] + min(add[3], 0)) * 2)) if mul else state.alpha
    tint = C.rgb([(mul[i] if mul else 127) + add[i] for i in range(3)])
    blend = state.blend if state.blend > 1 else 0
    out = [state.graphic, alpha] + [round(float(v), 4) for v in state.matrix]
    if tint != 0xFFFFFF or blend:
        out.append(tint)
    if blend:
        out.append(blend)
    return [out]


effect_layers = C.layers


def convert(number):
    C.layers = layers
    try:
        data, textures = C.convert(number)
    finally:
        C.layers = effect_layers
    data['textures'] = [t.replace('gen-fx-', 'gen-monster-') for t in data['textures']]
    return data, textures


def listed():
    manifest = json.loads((SITE / 'versions.json').read_text(encoding='utf-8'))
    manifest = manifest.get('files', manifest)
    found = (re.fullmatch(r'anim/monster-(\d+)\.json', n.lstrip('/')) for n in manifest)
    return sorted(int(m[1]) for m in found if m)


def complete(data):
    return all((SITE / 'anim-half' / t).exists() for t in data['textures'])


def check():
    totals = collections.Counter()
    for number in listed():
        path = SITE / 'anim' / f'monster-{number}.json'
        if not path.exists():
            continue
        real = json.loads(path.read_text(encoding='utf-8'))
        if real['textures'][0].startswith('gen-'):
            continue
        mine, _ = convert(str(number))
        totals['files compared'] += 1
        for name, clip in real['clips'].items():
            for want, got in zip(clip['frames'], mine['clips'][name]['frames']):
                totals['frames'] += 1
                if len(want) != len(got):
                    totals['frames: layer count differs'] += 1
                    continue
                for a, b in zip(want, got):
                    totals['layers'] += 1
                    ta, tb = (e[8] if len(e) > 8 else 0xFFFFFF for e in (a, b))
                    totals['wrong matrix'] += any(abs(x - y) > 0.02 for x, y in zip(a[2:8], b[2:8]))
                    totals['wrong alpha'] += abs(a[1] - b[1]) > 2
                    totals['wrong tint'] += any(abs((ta >> s & 255) - (tb >> s & 255)) > 3
                                                for s in (0, 8, 16))
    print(dict(totals))


def build():
    failures, written = [], 0
    for number in listed():
        path = SITE / 'anim' / f'monster-{number}.json'
        if path.exists():
            if complete(json.loads(path.read_text(encoding='utf-8'))):
                continue
            (SITE.parent / 'tools' / 'replaced').mkdir(exist_ok=True)
            shutil.copy(path, SITE.parent / 'tools' / 'replaced' / path.name)
        try:
            data, textures = convert(str(number))
            for name, image in zip(data['textures'], textures):
                for folder, divisor in (('anim-half', 2), ('anim-quarter', 4)):
                    size = (max(1, image.width // divisor), max(1, image.height // divisor))
                    image.resize(size).save(SITE / folder / name, 'WEBP', quality=90)
            path.write_text(json.dumps(data, separators=(',', ':')), encoding='utf-8')
            written += 1
            print(number, 'written', flush=True)
        except Exception as error:  # keep going, report at the end
            failures.append(f'{number}: {type(error).__name__}: {error}')
    print(written, 'monsters written,', len(failures), 'failures', failures)


if __name__ == '__main__':
    check() if sys.argv[1:] == ['--check'] else build()
