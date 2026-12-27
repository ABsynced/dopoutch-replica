"""Faces, portraits, small images and class looks from the local Dofus install.

  python fill_extras.py            write what is missing (read only on Dofus, adds files only)

Stop it whenever you want: the next run continues where it stopped.
"""
import argparse
import collections
import json
import pathlib
import re
import sys
import time

SITE = pathlib.Path(__file__).resolve().parent.parent / 'site'
WEBP = {'format': 'WEBP', 'quality': 90}


def missing(pattern):
    manifest = json.loads((SITE / 'versions.json').read_text(encoding='utf-8'))
    manifest = manifest.get('files', manifest)
    found = (re.fullmatch(pattern, n) for n in manifest)
    return [m for m in found if m and not (SITE / m[0]).exists()]


def save(name, image):
    target = SITE / name
    target.parent.mkdir(parents=True, exist_ok=True)
    image.save(target, **(WEBP if target.suffix == '.webp' else {}))


def sprites(paths, wanted):
    """Every sprite whose name is wanted, with the largest picture for each name."""
    best = {}
    for path in paths:
        for obj in UnityPy.load(str(path)).objects:
            if obj.type.name not in ('Sprite', 'Texture2D'):
                continue
            key = (obj.peek_name() or '').lower()
            if key in wanted:
                image = obj.read().image
                if key not in best or image.width > best[key].width:
                    best[key] = image
    return best


def report(kind, todo, done):
    left = [n for n in todo if n not in done]
    print(f'{kind}: {len(done)} written, {len(left)} not found', left[:12], flush=True)


def faces(content):
    todo = {m[1]: m[0] for m in missing(r'ui/faces/(.+)\.webp')}
    if todo:
        found = sprites([content / 'Picto/UI/cosmetic_assets_2x.bundle'], set(todo))
        for key, image in found.items():
            save(todo[key], image)
        report('faces', todo, found)


def portraits(content):
    todo = {int(m[1]): m[0] for m in missing(r'ui/portraits/(\d+)\.webp')}
    if todo:
        root = dataroot.load_root(str(content / 'Data/data_assets_monstersdataroot.asset.bundle'))
        monsters = {int(k): v for k, v in dataroot.normalize(root)[0].items()}
        picture = {n: str(monsters[n]['gfxId']) for n in todo if n in monsters}
        found = sprites([content / 'Picto/Monsters/monster_assets_2x.bundle'], set(picture.values()))
        done = [n for n in todo if picture.get(n) in found]
        for number in done:
            save(todo[number], found[picture[number]])
        report('portraits', todo, done)


def small(content, aa):
    todo = collections.defaultdict(list)
    for match in missing(r'ui/(?!faces/|portraits/)(?:.*/)?([^/]+)\.(?:png|webp)'):
        todo[match[1].lower()].append(match[0])
    if todo:
        paths = [content / 'Picto/Spells/spell_assets_2x.bundle'] + sorted(aa.rglob('*.bundle'))
        found = sprites(paths, set(todo))
        for key, image in found.items():
            for name in todo[key]:
                save(name, image.resize((image.width // 2, image.height // 2))
                     if '/spells/1x/' in name else image)
        report('small images', todo, found)


def class_looks(seconds, share, shares):
    todo = missing(r'anim/skin-(\d+)-(\d+)\.json')[share::shares]
    started, written, failures = time.time(), 0, []
    for match in todo:
        if seconds and time.time() - started > seconds:
            print('time limit reached: run again')
            break
        number, name = match[1], f'{match[1]}-{match[2]}'
        try:
            data, textures = fill_skins.convert(number)
            data['textures'] = [f'gen-skin-{name}-{i}.webp' for i in range(len(textures))]
            for file, image in zip(data['textures'], textures):
                for folder, divisor in (('anim-half', 2), ('anim-quarter', 4)):
                    size = (max(1, image.width // divisor), max(1, image.height // divisor))
                    image.resize(size).save(SITE / folder / file, **WEBP)
            (SITE / match[0]).write_text(json.dumps(data, separators=(',', ':')), encoding='utf-8')
            written += 1
        except Exception as error:  # keep going, report at the end
            failures.append(f'{name}: {type(error).__name__}: {error}')
    print('class looks:', written, 'of', len(todo), 'written,', len(failures), 'failures', failures[:5],
          flush=True)


if __name__ == '__main__':
    dofus = r'D:\dofus\Dofus-dofus3\Dofus_Data\StreamingAssets'
    parser = argparse.ArgumentParser()
    parser.add_argument('--lab', default=r'D:\REA\eliotrope-lab-main\tools')
    parser.add_argument('--content', type=pathlib.Path, default=dofus + r'\Content')
    parser.add_argument('--aa', type=pathlib.Path, default=dofus + r'\aa')
    parser.add_argument('--skins', type=pathlib.Path)
    parser.add_argument('--seconds', type=int, default=0, help='time limit for the class looks')
    parser.add_argument('--share', default='0/1')
    options = parser.parse_args()
    sys.path.append(options.lab)
    import anim_lib
    import dataroot
    import fill_skins
    import UnityPy
    fill_skins.A = anim_lib
    skins = options.skins or options.content / 'Characters/Skins'
    anim_lib.skin_bundle_path = lambda n: str(skins / f'skins_assets_skin_{n}.bundle')
    share = [int(v) for v in options.share.split('/')]
    if share[0] == 0:
        faces(options.content)
        portraits(options.content)
        small(options.content, options.aa)
    class_looks(options.seconds, *share)
