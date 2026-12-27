"""Build DoPoutch spell effect files from the local Dofus install (read only).

  python convert_fx.py --check        compare with the effect files already in site/
  python convert_fx.py 7957 8980 ...  write the missing effects into site/ (never overwrites)

Needs the virtualenv of D:\\REA\\eliotrope-lab-main (UnityPy, Pillow, numpy).
"""
import collections
import json
import pathlib
import sys

sys.path.append(r'D:\REA\eliotrope-lab-main\tools')
import anim_lib as A  # noqa: E402

SITE = pathlib.Path(__file__).resolve().parent.parent / 'site'


def rgb(values):
    r, g, b = (max(0, min(255, round(v / 127 * 255))) for v in values[:3])
    return (r << 16) | (g << 8) | b


def layers(state, silhouette):
    """Entries for one node. A colour add is drawn as a white silhouette of the part,
    on top in additive blend, or alone when the multiply colour removes the texture."""
    mul = [A.s8(v) for v in state.mul] if state.mul else None
    add = [A.s8(v) for v in state.add] if state.add else [0, 0, 0, 0]
    alpha = max(0, min(255, (mul[3] + min(add[3], 0)) * 2)) if mul else state.alpha
    matrix = [round(float(v), 4) for v in state.matrix]

    def entry(part, tint, blend):
        out = [part, alpha] + matrix
        if tint != 0xFFFFFF or blend:
            out.append(tint)
        if blend:
            out.append(blend)
        return out

    blend = state.blend if state.blend > 1 else 0
    has_add = any(v > 0 for v in add[:3])
    if has_add and mul and not any(mul[:3]):
        return [entry(silhouette, rgb(add), blend)]
    # A negative add darkens the texture itself; a positive one goes to the overlay.
    base = [(mul[i] if mul else 127) + min(add[i], 0) for i in range(3)]
    out = [entry(state.graphic, rgb(base), blend)]
    if has_add:
        out.append(entry(silhouette, rgb(add), 8))
    return out


def whiten(image):
    white = image.copy()
    white.paste((255, 255, 255), (0, 0) + image.size)
    white.putalpha(image.getchannel('A'))
    return white


def convert(bundle_name):
    bone = A.BoneBundle(bundle_name)
    symbols, parts = [], []
    for graphic in bone.graphics:
        indexes = []
        part = bone.geo.parts.get(graphic)
        for chunk in part['skinChunks'] if part else []:
            start, count = chunk['startVertexIndex'], chunk['vertexCount']
            first, length = chunk['startIndexIndex'], chunk['indexCount']
            positions = [round(float(v), 2) for xy in bone.geo.pos[start:start + count] for v in xy]
            uvs = [round(float(v), 5) for u, w in bone.geo.uv[start:start + count] for v in (u, 1 - w)]
            indexes.append(len(symbols))
            symbols.append({'positions': positions, 'uvs': uvs,
                            'indices': [int(v) for v in bone.geo.tris[first:first + length]],
                            'tint': 0xFFFFFF, 'texture': chunk['textureIndex']})
        parts.append(indexes)

    # A second copy of every part, drawn from white silhouettes of the textures.
    count, atlases = len(parts), len(bone.geo.textures)
    for indexes in list(parts):
        copies = []
        for index in indexes:
            copies.append(len(symbols))
            symbols.append(dict(symbols[index], texture=symbols[index]['texture'] + atlases))
        parts.append(copies)

    clips = {}
    for name in bone.anims:
        animation = bone.anim(name)
        frames = []
        for states in A.evaluate(animation):
            entries = []
            for state in states:
                if state.graphic < 0 or state.matrix is None or not parts[state.graphic]:
                    continue
                entries += layers(state, count + state.graphic)
            frames.append(entries)
        clips[name] = {'labels': [[f, text] for f, text in animation.labels
                                  if not text.startswith('Sound')], 'frames': frames}
    # "gen-" keeps converted textures from overwriting any file taken from the site.
    textures = [f'gen-fx-{bundle_name}-{i}.webp' for i in range(atlases * 2)]
    data = {'v': 2, 'fps': bone.frame_rate, 'textures': textures, 'symbols': symbols, 'parts': parts,
            'slots': {}, 'anchors': {}, 'nodes': {}, 'body': [], 'nested': {}, 'clips': clips}
    return data, bone.geo.textures + [whiten(t) for t in bone.geo.textures]


def triangles(data, entry):
    """Rounded corner points of every non-empty triangle an entry draws."""
    out = []
    for index in data['parts'][entry[0]]:
        s = data['symbols'][index]
        p = s['positions']
        for i in range(0, len(s['indices']), 3):
            tri = s['indices'][i:i + 3]
            if len(set(tri)) == 3:
                out.append(tuple(sorted((round(p[2 * k]), round(p[2 * k + 1])) for k in tri)))
    return sorted(out)


def check():
    totals = collections.Counter()
    files = sorted((SITE / 'anim').glob('fx-*.json'))
    for path in files:
        number = path.stem[3:]
        if not number.isdigit() or not pathlib.Path(A.bone_bundle_path(number)).exists():
            totals['no source bundle'] += 1
            continue
        real = json.loads(path.read_text(encoding='utf-8'))
        try:
            mine, _ = convert(number)
        except Exception as error:  # report, keep checking the others
            totals['conversion error: ' + type(error).__name__] += 1
            continue
        totals['compared'] += 1
        same_frames = {n: len(c['frames']) for n, c in real['clips'].items()} == \
                      {n: len(c['frames']) for n, c in mine['clips'].items()}
        totals['same clips and frame counts'] += same_frames
        if not same_frames:
            continue
        exact = True
        for name, clip in real['clips'].items():
            for want, got in zip(clip['frames'], mine['clips'][name]['frames']):
                totals['frames'] += 1
                if len(want) != len(got):
                    exact = False
                    continue
                totals['frames: same layer count'] += 1
                for a, b in zip(want, got):
                    totals['layers'] += 1
                    ok_matrix = all(abs(x - y) < 0.02 for x, y in zip(a[2:8], b[2:8]))
                    ok_alpha = abs(a[1] - b[1]) <= 2
                    ta, tb = (e[8] if len(e) > 8 else 0xFFFFFF for e in (a, b))
                    ok_tint = all(abs((ta >> s & 255) - (tb >> s & 255)) <= 3 for s in (0, 8, 16))
                    # The site's renderer treats unknown blend values as normal.
                    ok_blend = len({e[9] if len(e) > 9 and e[9] <= 14 else 0 for e in (a, b)}) == 1
                    ok_mesh = totals['layers'] % 25 != 1 or triangles(real, a) == triangles(mine, b)
                    for label, ok in (('matrix', ok_matrix), ('alpha', ok_alpha), ('tint', ok_tint),
                                      ('blend', ok_blend), ('mesh (sampled)', ok_mesh)):
                        totals['wrong ' + label] += not ok
                    exact &= ok_matrix and ok_alpha and ok_tint and ok_blend and ok_mesh
        totals['files fully matching'] += exact
    print(len(files), 'effect files in site')
    for key, value in totals.items():
        print(f'  {key}: {value}')


def write(numbers):
    for number in numbers:
        target = SITE / 'anim' / f'fx-{number}.json'
        if target.exists():
            continue
        if not pathlib.Path(A.bone_bundle_path(number)).exists():
            print(number, 'no source bundle')
            continue
        data, textures = convert(number)
        for name, image in zip(data['textures'], textures):
            for folder, divisor in (('anim-half', 2), ('anim-quarter', 4)):
                (SITE / folder).mkdir(exist_ok=True)
                small = image.resize((max(1, image.width // divisor), max(1, image.height // divisor)))
                small.save(SITE / folder / name, 'WEBP', quality=90)
        target.write_text(json.dumps(data, separators=(',', ':')), encoding='utf-8')
        print(number, 'written')


if __name__ == '__main__':
    if sys.argv[1:] == ['--check']:
        check()
    else:
        write(sys.argv[1:])
