"""Build missing sounds from the local Dofus install (read only, adds files only).

  python fill_sounds.py --check   compare the lengths with the sounds taken from the site
  python fill_sounds.py           write the missing sounds that can be identified

Needs: pip install fsb5 (and libogg / libvorbis, which fsb5 uses).
Sounds whose source is not certain are listed in fill_sounds_unsure.txt, not written.
"""
import argparse
import collections
import json
import pathlib
import re
import struct
import time

import fsb5

MADE_HERE = 1797000000  # files older than this came from the site and are never replaced
SITE = pathlib.Path(__file__).resolve().parent.parent / 'site'
AUDIO = SITE / 'audio'
CLASSES = {1: 'Feca', 2: 'Osamodas', 3: 'Enutrof', 4: 'Sram', 5: 'Xelor', 6: 'Ecaflip',
           7: 'Eniripsa', 8: 'Iop', 9: 'Cra', 10: 'Sadida', 11: 'Sacrieur', 12: 'Pandawa',
           13: 'Roublard', 14: 'Zobal', 15: 'Steamer', 16: 'Eliotrope', 17: 'Huppermage',
           18: 'Ouginak', 20: 'Forgelance', 21: 'Bellaphone'}
VOICES = {'death': 'Mort', 'hit': 'Hit', 'short': 'AttaqueCourte', 'medium': 'AttaqueMoyenne',
          'long': 'AttaqueLongue', 'hum-question': 'HumInterrogation', 'laugh': 'RireCourt',
          'laugh-long': 'RireLong', 'spawn': 'Spawn'}


# Generic sounds: end of the site's name, then the name inside the banks.
GENERIC = {
    'hit-flesh': r'hits ?_dofus_flesh', 'animhit-flesh': r'hits ?_dofus_flesh',
    'hit-ghost': 'hits_dofus_ghost', 'hit-rock-small': 'hits_dofus_rock_small',
    'hit-plate': 'NPC_Foleys_ArmureElements_AnimHit_Gen',
    'death-explosion-a': 'Gen_Explosion_Death', 'death-fire': 'GEN_Death_Fire',
    'death-ghost': 'NPC_Foleys_Fant[oô]me_AnimMort.*|GEN_Death_Ghost', 'death-paper': 'GEN_Death_Paper',
    'death-squish': 'GEN_Death_Squish', 'fx-electric-sparks': 'Gen_SparkElec',
    'fx-explosion': 'Gen_Explosion', 'fx-impact-fire': 'Gen_FireImpact',
    'fx-impact-rock': 'Gen_RockImpact', 'fx-magic-medium': 'GEN_FX_Magic_Medium',
    'fx-magic-soft': 'GEN_Fx_Magic_Soft', 'fx-squish': 'Gen_Squish',
    'fx-water-splash-hard': 'GEN_Fx_Water_Splash', 'step-hoof-walk': 'Gen_Sabot_Step_Marche',
    'step-hoof-run': 'Gen_Sabot_Step_Course', 'step-sand-walk': 'Gen_Sable_Marche',
    'step-tiny': 'Gen_TinySteps', 'step-flap': 'GEN_Wing_Flap', 'step-grass-heavy': 'Gen_BigStepGrass',
    'step-paw-walk': 'GEN_Paw_Walk', 'step-paw-wet': 'Gen_WetPawSteps', 'step-small': 'Step_GEN_Boot',
    'foley-heavy': 'Avatar_Foley_Heavy', 'foley-light': 'Avatar_Foley_Light', 'player-hit': r'hits ?_dofus_flesh',
}
VOICE = re.compile(r'^14\d{5}_|_GEN_(?!Hit|Death|Step|Paw|Fx|FX)|_Voix_|_Barks?(_\d+)?$|2353Bark', re.I)
WALK = re.compile(r'Step|Sabot|Talon|_Paw|PawCourse|Sable_|_Fsp|_Fly|Wing|AnimMarche(_\d+)?$|AnimCourse(_\d+)?$')


def slug(name):
    return re.sub(r'[^a-z0-9]+', '-', name.lower()).strip('-')


def tail(name):
    """Name without its last number, and that number."""
    match = re.fullmatch(r'(.*?)[_-]0*(\d+)', name)
    return (match[1], int(match[2])) if match else (name, 0)


class Bank:
    def __init__(self, path):
        self.sounds = {}
        data = path.read_bytes() if path.exists() else b''
        at = data.find(b'FSB5')
        while at >= 0:
            try:
                bank = fsb5.FSB5(data[at:])
                for sample in bank.samples:
                    self.sounds.setdefault(sample.name, (bank, sample))
            except Exception:  # the four letters can occur inside a sound
                pass
            at = data.find(b'FSB5', at + 4)
        # Ambient layers shared by many banks are never the sound we look for.
        self.names = [n for n in self.sounds if not n.startswith('AMB_')]


class Finder:
    def __init__(self, folder):
        self.folder, self.cache = pathlib.Path(folder), {}
        self.fights = {}
        for path in sorted(self.folder.glob('Player_Fight_*.bank')):
            for name in self.bank(path.stem).names:
                match = re.search(r'_(Anim[A-Za-z]+\d*)$', name)
                if match:
                    self.fights.setdefault(match[1], []).append((path.stem, name))

    def bank(self, name):
        if name not in self.cache:
            if len(self.cache) > 60:
                for key in [k for k in self.cache if k.isdigit()]:
                    del self.cache[key]
            self.cache[name] = Bank(self.folder / f'{name}.bank')
        return self.cache[name]

    def pick(self, bank, names, index):
        names = sorted(set(names), key=lambda n: (tail(n)[1], n))
        return (bank, names[index - 1]) if 0 < index <= len(names) else None

    def find(self, name):
        """(kind, (bank, sound) or None) for one file name of the site."""
        kind, found = self.first(name)
        return (kind, found) if found else (kind + ', by family', self.family(name))

    def monster(self, bank, animation, part, index):
        names = self.bank(bank).names
        voices = [n for n in names if VOICE.search(n) and 'Silence' not in n]
        others = [n for n in names if n not in voices]
        base = re.sub(r'\d+$', '', animation[4:])
        if part == 'bark':
            words = {'Attaque': 'Att', 'Mort': 'Mort|Death'}.get(base, base)
            for pattern in (rf'_{animation}(\D|$)', rf'({words})', 'Hit' if base == 'Mort' else 'Att'):
                found = [n for n in voices if re.search(pattern, n)]
                if found:
                    return self.pick(bank, found, index)
            return None
        exact = [n for n in others if re.search(rf'_{animation}(_Fsp|_Wings)?(_\d+)?$', n)]
        if base in ('Marche', 'Course'):
            walk = [n for n in others if WALK.search(n) and '_to_' not in n]
            fast = [n for n in walk if re.search('Course|Run', n)]
            slow = [n for n in walk if n not in fast]
            return self.pick(bank, exact or (fast or slow if base == 'Course' else slow or fast), index)
        if base == 'Hit':
            return self.pick(bank, exact + [n for n in others if n not in exact
                                            and re.search(r'hits ?_|_GEN_Hit_|AnimHit', n)], index)
        if base == 'Mort':
            return self.pick(bank, exact or [n for n in others if re.search('Death|Mort', n)], index)
        return None

    def family(self, name):
        match = re.fullmatch(r'monster-(\d+)-(Anim\w+?)-(sfx|step|bark)\d?-(\d+)', name)
        if match:
            return self.monster(match[1], match[2], match[3], int(match[4]))
        match = re.fullmatch(r'(?:fx|bone)-(\d+)-anim(\w+?)-(sfx|bark)-(\d+)', name)
        if match:
            return self.monster(match[1], 'Anim' + match[2].capitalize(), match[3], int(match[4]))
        match = re.fullmatch(r'bone-(\d+)-bark-.*?-anim(\w+?)-bark-(\d+)', name)
        if match:
            return self.monster(match[1], 'Anim' + match[2].capitalize(), 'bark', int(match[3]))
        match = re.fullmatch(r'attack-(Anim[A-Za-z]+)(\d+)', name)
        if match:
            for path in sorted(self.folder.glob('Player_Fight_*.bank')):
                for sound in self.bank(path.stem).names:
                    if re.search(rf'_{match[1]}_?{match[2]}$', sound):
                        return path.stem, sound
        match = re.fullmatch(r'bark-(.+)-(\d+)(f?)-(\d+)', name)
        if match and match[1] in VOICES:
            who = f"Avatar_Bark_{CLASSES[int(match[2])]}_{'Femme' if match[3] else 'Homme'}_{VOICES[match[1]]}_"
            names = [n for n in self.bank('Player_Barks').names if n.startswith(who)]
            # Prefer a take whose number the site does not use.
            names.sort(key=lambda n: -tail(n)[1])
            return ('Player_Barks', names[int(match[4]) % len(names)]) if names else None
        match = re.fullmatch(r'(.+?)-(\d+)', name)
        if match:
            for end, sound in GENERIC.items():
                if match[1].endswith(end):
                    names = [n for n in self.bank('GEN_Bones_FX').names
                             if re.fullmatch(rf'(\d+_)?({sound})[_\d]*', n)]
                    names.sort(key=lambda n: (int((re.match(r'\d+', n) or [0])[0]), n))
                    return ('GEN_Bones_FX', names[(int(match[2]) - 1) % len(names)]) if names else None
        match = re.fullmatch(r'fx-(\d+)', name)
        if match:
            names = [n for n in self.bank(match[1]).names if not VOICE.search(n) and '_FX' in n]
            return (match[1], min(names, key=len)) if names else None
        return None

    def first(self, name):
        match = re.fullmatch(r'attack-(Anim\w+)', name)
        if match:
            found = self.fights.get(match[1], [])
            return 'attack', found[0] if len(found) == 1 else None
        match = re.fullmatch(r'bark-(.+)-(\d+)(f?)-(\d+)', name)
        if match and match[1] in VOICES:
            who = f"Avatar_Bark_{CLASSES[int(match[2])]}_{'Femme' if match[3] else 'Homme'}_"
            wanted = f'{who}{VOICES[match[1]]}_{int(match[4]):02d}'
            return f'voice {match[1]}', ('Player_Barks', wanted) \
                if wanted in self.bank('Player_Barks').sounds else None
        match = re.fullmatch(r'fx-(\d+)(?:-(\d+))?', name)
        if match:
            bank = self.bank(match[1])
            if match[2]:
                numbered = [n for n in bank.names if tail(n)[1] and tail(n)[1] < 100]
                return 'effect, numbered', self.pick(match[1], numbered or bank.names, int(match[2]))
            if len(bank.names) == 1:
                return 'effect', (match[1], bank.names[0])
            exact = [n for n in bank.names if re.search(r'(^|_)FX(_0?1)?$', n)]
            return 'effect, several', (match[1], exact[0]) if len(exact) == 1 else None
        match = re.fullmatch(r'(fx|bone)-(\d+)-(.+)-(\d+)', name)
        if match:
            kind = {'fx': 'effect, named', 'bone': 'transformation'}[match[1]]
            banks = [match[2], 'GEN_Bones_FX'] + ['Player_Fight_' + c for c in CLASSES.values()] \
                + ['Player_Fight_Commun']
            for bank in banks:
                names = [n for n in self.bank(bank).names
                         if match[3] in (slug(n), slug(tail(n)[0]))]
                found = self.pick(bank, names, int(match[4]))
                if found:
                    return kind, found
            return kind, None
        match = re.fullmatch(r'monster-(\d+)-(Anim\w+?)-(sfx|step)-(\d+)', name)
        if match:
            sources = [n for n in self.bank(match[1]).names if not VOICE.search(n)
                       and not re.match(r'31000', n)]
            names = [n for n in sources if re.search(rf'_{match[2]}(_Fsp)?(_\d+)?$', n)]
            if not names:  # some banks write Attaque3 instead of AnimAttaque3
                names = [n for n in sources if re.search(rf'_{match[2][4:]}(_\d+)?$', n)]
            if not names and match[2] == 'AnimCourse':  # runs on the walking steps
                names = [n for n in sources if re.search(r'_AnimMarche_Fsp(_\d+)?$', n)]
            return f'monster {match[3]}', self.pick(match[1], names, int(match[4]))
        match = re.fullmatch(r'monster-(\d+)-Anim(Attaque|Hit|Mort)\d*-bark-(\d+)', name)
        if match:
            names = [n for n in self.bank(match[1]).names
                     if re.search(rf'_(GEN|Voix)_\w*_{match[2]}(_?\d+)?$', n)]
            names.sort()
            index = int(match[3])
            return 'monster voice', (match[1], names[index - 1]) if index <= len(names) else None
        return name.split('-')[0] + ' (other)', None

    def seconds(self, found):
        sample = self.bank(found[0]).sounds[found[1]][1]
        return sample.samples / sample.frequency

    def ogg(self, found):
        bank, sample = self.bank(found[0]).sounds[found[1]]
        return bytes(bank.rebuild_sample(sample))


def ogg_seconds(path):
    data = path.read_bytes()
    rate = struct.unpack('<I', data[data.find(b'\x01vorbis') + 12:][:4])[0]
    return struct.unpack('<q', data[data.rfind(b'OggS') + 6:][:8])[0] / rate


def listed():
    manifest = json.loads((SITE / 'versions.json').read_text(encoding='utf-8'))
    manifest = manifest.get('files', manifest)
    return sorted(n[6:-4] for n in manifest if n.startswith('audio/') and n.endswith('.ogg'))


def check(finder):
    good, bad = collections.Counter(), collections.defaultdict(list)
    for name in listed():
        path = AUDIO / f'{name}.ogg'
        if not path.exists():
            continue
        kind, found = finder.find(name)
        if found is None:
            bad[kind].append((name, 'not found'))
        elif abs(finder.seconds(found) - ogg_seconds(path)) < 0.03:
            good[kind] += 1
        else:
            bad[kind].append((name, found[1], round(ogg_seconds(path), 2), round(finder.seconds(found), 2)))
    for kind in sorted(set(good) | set(bad)):
        print(f'{kind}: {good[kind]} right, {len(bad[kind])} not', bad[kind][:5])


def repair(finder):
    """Write monster sounds again when an earlier version of this tool chose another source."""
    fixed = 0
    for name in listed():
        path = AUDIO / f'{name}.ogg'
        if name.startswith('monster-') and path.exists() and path.stat().st_mtime > MADE_HERE:
            found = finder.find(name)[1]
            if found and finder.ogg(found) != path.read_bytes():
                path.write_bytes(finder.ogg(found))
                fixed += 1
    print(fixed, 'monster sounds corrected', flush=True)


def build(finder, seconds, skip):
    started, written, unsure = time.time(), collections.Counter(), collections.defaultdict(list)
    for name in listed():
        path = AUDIO / f'{name}.ogg'
        if path.exists():
            continue
        if seconds and time.time() - started > seconds:
            print('time limit reached: run again')
            break
        kind, found = finder.find(name)
        if found is None or kind in skip:
            unsure[kind].append(name)
            continue
        try:
            path.write_bytes(finder.ogg(found))
            written[kind] += 1
        except Exception as error:  # keep going, report at the end
            unsure[f'{kind}: {type(error).__name__}'].append(name)
    print(sum(written.values()), 'written', dict(written))
    print('not written:', {k: len(v) for k, v in unsure.items()})
    text = ''.join(f'{kind}\n' + ''.join(f'  {n}\n' for n in names) for kind, names in unsure.items())
    (SITE.parent / 'tools/fill_sounds_unsure.txt').write_text(text, encoding='utf-8')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--check', action='store_true')
    parser.add_argument('--seconds', type=int, default=0, help='stop after this long')
    parser.add_argument('--skip', default='', help='kinds not to write, separated by ;')
    parser.add_argument('--banks', default=r'D:\dofus\Dofus-dofus3\Dofus_Data\StreamingAssets'
                                           r'\Content\Audio\Banks\Desktop')
    options = parser.parse_args()
    finder = Finder(options.banks)
    if options.check:
        check(finder)
    else:
        repair(finder)
        build(finder, options.seconds, options.skip.split(';'))
