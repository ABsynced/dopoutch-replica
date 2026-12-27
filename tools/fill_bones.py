"""Class transformations (anim/bone-N-CLASS) and the other sizes of the two maps.

  python fill_bones.py            write what is missing (read only on Dofus, adds files only)
"""
import argparse
import json
import pathlib
import re
import sys

from PIL import Image

SITE = pathlib.Path(__file__).resolve().parent.parent / 'site'


def maps():
    """The game asks for name-x1 (low), name-x2 (medium) and name (high) of each map picture."""
    for source in sorted((SITE / 'maps').glob('*-x2.webp')):
        for ending, factor in (('-x1', 0.5), ('', 2)):
            target = source.with_name(source.name.replace('-x2', ending))
            if not target.exists():
                picture = Image.open(source).convert('RGBA')
                size = (round(picture.width * factor), round(picture.height * factor))
                picture.resize(size, Image.LANCZOS).save(target, 'WEBP', quality=88)
                print(target.name, size)


def transformations():
    manifest = json.loads((SITE / 'versions.json').read_text(encoding='utf-8'))
    manifest = manifest.get('files', manifest)
    for name in manifest:
        match = re.fullmatch(r'anim/bone-(\d+)-(\d+)(-f)?\.json', name)
        target = SITE / name
        if not match or target.exists():
            continue
        number, breed, female = match.groups()
        if not pathlib.Path(A.bone_bundle_path(number)).exists():
            print(name, 'not in this Dofus install')
            continue
        builder = convert_breed.Builder(breed)
        if female:
            looks = json.loads((SITE / 'data/appearances.json').read_text(encoding='utf-8'))[breed]
            builder.body = A.Skin(next(e[1] for e in looks['bodies'][1] if e[2] == 'De base')).geo
            builder.head = A.Skin(looks['heads'][1][0][1]).geo
        bone, clips = A.BoneBundle(number), {}
        for clip in bone.anims:
            animation = bone.anim(clip)
            clips[clip] = {'labels': [[f, t] for f, t in animation.labels if not t.startswith('Sound')],
                           'frames': [builder.frame(bone, s) for s in A.evaluate(animation)]}
        prefix = 'gen-' + target.stem
        data = {'v': 2, 'fps': bone.frame_rate,
                'textures': [f'{prefix}-{i}.webp' for i in range(len(builder.textures))],
                'symbols': builder.symbols, 'parts': builder.parts, 'slots': builder.slots,
                'anchors': {}, 'nodes': builder.nodes, 'body': builder.body_parts, 'nested': {},
                'clips': clips}
        for file, image in zip(data['textures'], builder.textures):
            for folder, divisor in (('anim-half', 2), ('anim-quarter', 4)):
                size = (max(1, image.width // divisor), max(1, image.height // divisor))
                image.resize(size).save(SITE / folder / file, 'WEBP', quality=90)
        target.write_text(json.dumps(data, separators=(',', ':')), encoding='utf-8')
        print(name, len(clips), 'animations,', len(data['textures']), 'textures,',
              target.stat().st_size // 1024, 'KB', flush=True)


if __name__ == '__main__':
    dofus = r'D:\dofus\Dofus-dofus3\Dofus_Data\StreamingAssets\Content\Characters'
    parser = argparse.ArgumentParser()
    parser.add_argument('--lab', default=r'D:\REA\eliotrope-lab-main\tools')
    parser.add_argument('--bones', default=dofus + r'\Bones')
    parser.add_argument('--skins', default=dofus + r'\Skins')
    options = parser.parse_args()
    sys.path.append(options.lab)
    import anim_lib as A
    A.bone_bundle_path = lambda n: str(pathlib.Path(options.bones) / f'bones_assets_bone_{n}.bundle')
    A.skin_bundle_path = lambda n: str(pathlib.Path(options.skins) / f'skins_assets_skin_{n}.bundle')
    import convert_breed
    maps()
    transformations()
