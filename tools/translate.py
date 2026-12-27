"""Translate the French data copies into English and Spanish, from the local Dofus install.

  python translate.py --check    compare with the English files taken from the site
  python translate.py            translate every file that is still French, or absent

The numbers of a spell never change: only texts are replaced. Text the game files do not
have is left in French and counted. A replaced file is first copied to tools/replaced/.
"""
import argparse
import collections
import html
import json
import pathlib
import re
import shutil
import sys

SITE = pathlib.Path(__file__).resolve().parent.parent / 'site'
REPLACED = SITE.parent / 'tools' / 'replaced'
POINTER = re.compile(r'\{\{spell,\d+,\d+::(.*)\}\}')
FIELDS = {'spells': ('nameId', 'descriptionId'), 'spellstates': ('nameId', 'descriptionId'),
          'effects': ('descriptionId',), 'monsters': ('nameId',), 'items': ('nameId',),
          'itemtypes': ('nameId',), 'itemsets': ('nameId',), 'breeds': ('shortNameId',)}


# Short texts the site composes itself: French pattern, English, Spanish.
PHRASES = [
    (r'\+(\d+) Portée maximale', r'+\1 Maximum Range', r'+\1 de alcance máximo'),
    (r'-(\d+) Portée minimale', r'-\1 Minimum Range', r'-\1 de alcance mínimo'),
    (r'-(\d+) PA', r'-\1 AP', r'-\1 PA'),
    (r'ligne de vue désactivée', 'line of sight off', 'línea de visión desactivada'),
    (r'Portée modifiable', 'modifiable Range', 'alcance modificable'),
    (r'-(\d+) de relance', r'-\1 cooldown', r'-\1 de reutilización'),
    (r'\+(\d+) lancer par tour', r'+\1 cast per turn', r'+\1 lanzamiento por turno'),
    (r'\+(\d+) lancer par cible', r'+\1 cast per target', r'+\1 lanzamiento por objetivo'),
    (r'\+(\d+)% Critique', r'+\1% Critical', r'+\1% de crítico'),
    (r'lancer en ligne désactivé', 'straight-line casting off', 'lanzamiento en línea desactivado'),
    (r'\+(\d+) dégâts de base', r'+\1 base damage', r'+\1 de daños de base'),
    (r'\+(\d+) Dommages', r'+\1 Damage', r'+\1 de daños'),
    (r'case occupée nécessaire désactivée', 'occupied cell needed off',
     'casilla ocupada necesaria desactivada'),
    (r'(-?\d+%?)', r'\1', r'\1'),
    (r'(\d+) max\. (\d+)', r'Max. \1 \2', r'\1 máx. \2'),
    (r'Repousse de (\d+) case', r'Pushes back \1 cell', r'Hace retroceder \1 casilla'),
    (r'Attire de (\d+) case', r'Attracts by \1 cell', r'Atrae \1 casilla'),
    (r'Avance de (\d+) case', r'Advances by \1 cell', r'Avanza \1 casilla'),
    (r'Vole (\d+) PM', r'Steals \1 MP', r'Roba \1 PM'),
    (r'Vole (\d+) à (\d+) Kamas', r'Steals \1 to \2 kamas', r'Roba de \1 a \2 kamas'),
    (r'Nombre de victimes', 'Number of victims', 'Número de víctimas'),
]


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


class Translator:
    def __init__(self, content, language):
        self.column = {'en': 1, 'es': 2}[language]
        self.french = I18n(str(content / 'I18n/fr.bin'))
        self.target = I18n(str(content / f'I18n/{language}.bin'))
        self.ids = GAME
        self.left = collections.Counter()
        self.changed = collections.Counter()
        self.reverse = None

    def by_text(self, french):
        """Translation of a text whose id is unknown, when every match agrees."""
        if self.reverse is None:
            self.reverse = collections.defaultdict(list)
            for number in self.french.ids:
                self.reverse[self.french.get(number)].append(number)
        found = collections.Counter(self.target.get(i) for i in self.reverse.get(french, ()))
        found.pop(None, None)
        return found.most_common(1)[0][0].removeprefix('[!] ') if found else None

    def phrase(self, french):
        for row in PHRASES:
            match = re.fullmatch(row[0], french)
            if match:
                return match.expand(row[self.column])
        if ' : ' in french:
            left, right = french.split(' : ', 1)
            left = self.by_text(left) or self.phrase(left)
            right = self.phrase(right)
            return f'{left}: {right}' if left and right else None
        return None

    def text(self, french, table, number, field, kind):
        text_id = self.ids[table].get(int(number), {}).get(field) if table else None
        new = self.target.get(text_id) if text_id else None
        if not french:  # some texts exist in one language only
            return new or french
        if new:
            now = self.french.get(text_id) or ''
            pointer = POINTER.fullmatch(now)
            if (pointer[1] if pointer else now) != french:
                self.changed[kind] += 1
            pointer = POINTER.fullmatch(new)
            return pointer[1] if pointer else new
        new = self.by_text(french) or self.phrase(french)
        if not new:
            self.left[kind] += 1
        return new or french

    # -- one function per kind of file -------------------------------------------
    def game(self, data):
        for key, spell in data['spells'].items():
            spell['name'] = self.text(spell['name'], 'spells', key, 'nameId', 'spell names')
            spell['description'] = self.text(spell['description'], 'spells', key, 'descriptionId',
                                             'spell descriptions')
        for key, summon in data['summons'].items():
            summon['name'] = self.text(summon['name'], 'monsters', key, 'nameId', 'summons')
        for key, state in data['states'].items():
            state['name'] = self.text(state['name'], 'spellstates', key, 'nameId', 'states')
            if state.get('description'):
                state['description'] = self.text(state['description'], 'spellstates', key,
                                                 'descriptionId', 'state descriptions')
            if state.get('effects'):
                state['effects'] = [self.text(t, None, 0, '', 'state effects')
                                    for t in state['effects']]
        for key, effect in data['effects'].items():
            effect['text'] = self.text(effect['text'], 'effects', key, 'descriptionId', 'effect labels')
        for key, label in data['markLabels'].items():
            data['markLabels'][key] = self.text(label, None, 0, '', 'mark labels')
        return data

    def spell_texts(self, data):
        for key, pair in data.items():
            pair[0] = self.text(pair[0], 'spells', key, 'nameId', 'item spell names')
            if len(pair) < 2:
                continue
            pair[1] = self.text(pair[1], 'spells', key, 'descriptionId', 'item spell descriptions')
        return data

    def action_filters(self, data):
        for entry in data['filters']:
            entry['name'] = self.text(entry['name'], None, 0, '', 'filters')
        return data

    def apparat(self, data):
        for key, entry in data.items():
            entry['name'] = self.text(entry['name'], 'items', key, 'nameId', 'cosmetic names')
        return data

    def more_apparat(self, data):
        # Lists of [item id, name, ...], at any depth.
        def walk(value):
            if isinstance(value, dict):
                value = list(value.values())
            if isinstance(value, list):
                if len(value) > 1 and isinstance(value[0], int) and isinstance(value[1], str):
                    value[1] = self.text(value[1], 'items', value[0], 'nameId', 'cosmetic names')
                for entry in value:
                    walk(entry)
        walk(data)
        return data

    def catalogue(self, data):
        for key, entry in data['types'].items():
            entry['name'] = self.text(entry['name'], 'itemtypes', key, 'nameId', 'item types')
        for key, entry in data['sets'].items():
            entry['name'] = self.text(entry['name'], None, 0, '', 'set names')
            for bonus in entry.get('bonus', []):
                self.effects(bonus)
        for entry in data['items']:
            entry['name'] = self.text(entry['name'], 'items', entry['id'], 'nameId', 'item names')
            self.effects(entry.get('effects', []))
        for entry in data['powers']:
            for field in ('name', 'croquetteName'):
                entry[field] = self.text(entry[field], None, 0, '', 'powers')
        return data

    def effects(self, effects):
        for effect in effects or []:
            if isinstance(effect, list) and len(effect) > 3 and isinstance(effect[3], str):
                effect[3] = self.text(effect[3], None, 0, '', 'item effect texts')


FILES = {'spell-texts.json': 'spell_texts', 'action-filters.json': 'action_filters',
         'apparat.json': 'apparat', 'apparat-plus.json': 'more_apparat',
         'items-catalogue.json': 'catalogue'}


def texts(data, path=()):
    if isinstance(data, dict):
        for key, value in data.items():
            yield from texts(value, path + (key,))
    elif isinstance(data, list):
        for index, value in enumerate(data):
            yield from texts(value, path + (index,))
    elif isinstance(data, str):
        yield path, data


def jobs():
    for path in sorted((SITE / 'data').glob('game-*.json')):
        yield path.name, 'game'
    yield from FILES.items()


def check(content):
    tool = Translator(content, 'en')
    totals, shown = collections.Counter(), 0
    for name, method in jobs():
        french, site = SITE / 'data' / name, SITE / 'en/data' / name
        if not site.exists() or site.read_bytes() == french.read_bytes() or name == 'game-21.json':
            continue
        before, want = dict(texts(read(french))), dict(texts(read(site)))
        got = dict(texts(getattr(tool, method)(read(french))))
        translated = [p for p in want if want[p] != before.get(p)]
        wrong = [p for p in want if got.get(p) != want[p]]
        print(name, len(translated), 'translated texts on the site,', len(wrong), 'differ here')
        for p in wrong[:6]:
            print('   ', p, '| site:', want[p][:90], '| here:', str(got.get(p))[:90])


def windows(tool, language):
    """Window layouts the language lacks: French layout, known texts translated."""
    made = 0
    for source in sorted((SITE / 'ui/windows').glob('*.html')):
        target = SITE / language / 'ui/windows' / source.name
        if target.exists():
            continue

        def swap(match):
            french = html.unescape(match[2]).strip()
            new = tool.by_text(french) if re.search('[A-Za-zÀ-ÿ]{2}', french) else None
            if new and re.search('[<>{}#]', new):
                new = None  # a template, not a finished text
            return match[1] + (html.escape(new) if new else match[2]) + match[3]

        page = source.read_text(encoding='utf-8')
        page = re.sub(r'(>)([^<>]+)(<)', swap, page)
        page = re.sub(r'(aria-label=")([^"]+)(")', swap, page)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(page, encoding='utf-8')
        made += 1
    return made


def translate(content):
    for language in ('en', 'es'):
        tool = Translator(content, language)
        done = 0
        for name, method in jobs():
            french, target = SITE / 'data' / name, SITE / language / 'data' / name
            source = read(french)
            if target.exists() and name != 'game-21.json' and target.read_bytes() != french.read_bytes():
                continue
            backup = REPLACED / f'{language}-data-{name}'
            if target.exists():
                if backup.exists():
                    continue  # translated by an earlier run
                REPLACED.mkdir(exist_ok=True)
                shutil.copyfile(target, backup)
            result = json.dumps(getattr(tool, method)(source), ensure_ascii=False,
                                separators=(',', ':'))
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(result, encoding='utf-8')
            done += 1
        done += windows(tool, language)
        print(language, done, 'files written; left in French:', dict(tool.left))
        print('   French text changed since the site was copied:', dict(tool.changed), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--check', action='store_true')
    parser.add_argument('--lab', default=r'D:\REA\eliotrope-lab-main\tools')
    parser.add_argument('--content', type=pathlib.Path,
                        default=r'D:\dofus\Dofus-dofus3\Dofus_Data\StreamingAssets\Content')
    options = parser.parse_args()
    sys.path.append(options.lab)
    import dataroot
    from i18n import I18n
    GAME = {}
    for table, fields in FIELDS.items():
        root = dataroot.load_root(str(options.content / f'Data/data_assets_{table}dataroot.asset.bundle'))
        entries, _ = dataroot.normalize(root)
        GAME[table] = {int(k): {f: v.get(f) for f in fields} for k, v in entries.items()}
        del root, entries
    (check if options.check else translate)(options.content)
