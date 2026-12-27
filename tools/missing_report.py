"""Write D:\\DoPoutch\\missing.html: every file of the site's list this copy lacks.

  python missing_report.py
"""
import base64
import collections
import io
import json
import pathlib
import re

from PIL import Image

ROOT = pathlib.Path(__file__).resolve().parent.parent
SITE = ROOT / 'site'
BONES = {'1575': 'Zobal transformation', '1576': 'Zobal transformation', '44': 'Pandawa, drunk',
         '4576': 'Pandawa transformation', '4828': 'Sacrieur transformation',
         '7045': 'Pandawa transformation', '7156': 'Forgelance transformation',
         '9025': 'Ouginak transformation', '9696': 'Osamodas transformation'}


def thumb(path):
    if not path.exists():
        return ''
    image = Image.open(path).convert('RGBA')
    image.thumbnail((56, 56))
    out = io.BytesIO()
    image.save(out, 'WEBP', quality=80)
    return 'data:image/webp;base64,' + base64.b64encode(out.getvalue()).decode()


def usage():
    """What each effect, attack animation, icon and monster number is used by."""
    use = collections.defaultdict(dict)
    names = {b['id']: b['name'] for b in json.loads((SITE / 'data/breeds.json').read_text(encoding='utf-8'))}
    for path in sorted((SITE / 'data').glob('game-*.json')):
        data = json.loads(path.read_text(encoding='utf-8'))
        own = names.get(data['breedId'], '')
        mine = set(data['classSpellIds'])
        for key, spell in data['spells'].items():
            who = own if int(key) in mine else ''
            entry = (spell['name'] or f'Spell {key}', who, spell['iconId'])
            scripts = ' '.join(spell.get('scripts') or [])
            for number in re.findall(r'"gfxId":\s*(\d+)', scripts):
                use['fx' + number].setdefault(entry[0], entry)
            for name in re.findall(r'"(Anim[A-Za-z]+\d*)"', scripts):
                use[name].setdefault(entry[0], entry)
            use[f"icon{spell['iconId']}"].setdefault(entry[0], entry)
        for key, summon in data['summons'].items():
            use[f"monster{summon['gfxId']}"].setdefault(summon['name'], (summon['name'], own, 'm' + key))
    return use


def main():
    manifest = json.loads((SITE / 'versions.json').read_text(encoding='utf-8'))
    manifest = manifest.get('files', manifest)
    have = {str(p.relative_to(SITE)).replace('\\', '/') for p in SITE.rglob('*') if p.is_file()}
    use, rows = usage(), collections.OrderedDict()
    for name in sorted(n for n in manifest if not n.endswith('/') and n not in have):
        stem = pathlib.PurePosixPath(name).stem
        texture = re.match(r'anim-(?:half|quarter)/((?:fx|monster|breed|pet|bone|skin)-.+?)-\d+\.webp$', name)
        if texture:
            options = (texture[1], re.sub(r'-\d+$', '', texture[1]))
            if any(f'anim/{o}.json' in have for o in options):
                continue
            stem = texture[1]
        key, what, group = '', '', 'Other'
        if name.startswith('audio/'):
            sound = re.match(r'(monster|fx|bone)-(\d+)-?(.*)', stem)
            if sound and sound[1] == 'monster':
                group, key = 'Monster sounds', 'monster' + sound[2]
                action = re.sub(r'\d*-(sfx|step\d?|bark).*', '', sound[3])
                kind = {'s': 'sound', 'b': 'voice'}[re.search(r'-(sfx|step|bark)', '-' + sound[3])[1][0]] \
                    if re.search(r'-(sfx|step|bark)', '-' + sound[3]) else 'sound'
                kind = 'footstep' if '-step' in sound[3] else kind
                words = {'Attaque': 'attack', 'Marche': 'walk', 'Course': 'run', 'Hit': 'hurt',
                         'Mort': 'death', 'Spawn': 'arrival', 'Tacle': 'tackle'}
                action = action.replace('Anim', '')
                what = f'{words.get(action, action)} {kind}'
            elif sound and sound[1] == 'fx':
                group, key, what = 'Spell sounds', 'fx' + sound[2], 'effect sound'
            elif sound:
                group, what = 'Transformation sounds', BONES.get(sound[2], 'transformation')
            elif stem.startswith('attack-'):
                group, key, what = 'Attack sounds', stem[7:], 'attack gesture sound'
            else:
                group, what = 'Other sounds', 'general sound'
        elif name.startswith(('anim-half/', 'anim-quarter/')):
            # Checked on 26 Dec 2026: no animation file of this copy names these pictures.
            group, what = 'Unused effect pictures', 'no animation in your copy uses it'
        elif name.startswith('anim/fx'):
            group, key, what = 'Spell effects', stem.replace('-', ''), 'visual effect'
        elif name.startswith('ui/spells'):
            group, key, what = 'Small images', 'icon' + stem, 'spell icon'
        elif name.startswith('ui/'):
            group, what = 'Small images', 'interface picture'
        elif name.startswith('maps/'):
            group, what = 'Unused map pictures', 'the game has no menu entry for this map'
        elif name.startswith('anim/appoint'):
            group, what = 'Site helper files', "made by the site's author, never in Dofus"
        row = rows.setdefault((group, stem), {'n': stem, 'g': group, 'w': what, 'f': [], 'u': []})
        row['f'].append(name)
        if key and not row['u']:
            for label, who, icon in list(use.get(key, {}).values())[:4]:
                picture = SITE / 'ui/portraits' / f'{icon[1:]}.webp' if str(icon).startswith('m') \
                    else SITE / 'ui/spells/2x' / f'{icon}.png'
                row['u'].append([label, who, thumb(picture)])
    data = list(rows.values())
    template = (pathlib.Path(__file__).with_name('missing_template.html')).read_text(encoding='utf-8')
    page = template.replace('/*DATA*/[]', json.dumps(data, ensure_ascii=False).replace('<', '\\u003c'))
    (ROOT / 'missing.html').write_text(page, encoding='utf-8')
    count = collections.Counter(r['g'] for r in data)
    print(sum(len(r['f']) for r in data), 'files in', len(data), 'rows', dict(count),
          'with a known user:', sum(bool(r['u']) for r in data))


if __name__ == '__main__':
    main()
