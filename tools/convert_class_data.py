"""Build a class data file (site/data/game-N.json) from the local Dofus install (read only).

  python convert_class_data.py --check 6   compare converted spells with the site's file
  python convert_class_data.py 21          write the data file for a class the site lacks

Spells shared by every class are taken from the Ecaflip file; the class's own spells,
the spells they trigger, their states and summons are converted from the game data.
"""
import collections
import json
import re
import sys

import convert_fx as C

sys.path.append(r'D:\REA\eliotrope-lab-main\tools')
import dataroot  # noqa: E402
from i18n import I18n  # noqa: E402

DATA = C.SITE / 'data'
CONTENT = C.A.GAME
TEMPLATE = 6
# Effects that cast or place another spell: diceNum is the spell id, diceSide its grade.
LINKS = {400, 401, 402, 792, 793, 1017, 1018, 1019, 1026, 1091, 1160, 2160, 2792, 2794}
STATE_EFFECTS = {950, 951, 952}
SUMMONS = {180, 181, 405, 1008, 1011, 1097}
LANGUAGES = ('fr', 'en', 'es')


def raw(name):
    return dataroot.load(f'{CONTENT}/Data/data_assets_{name}dataroot.asset.bundle')


class Game:
    def __init__(self, language):
        self.text = I18n(f'{CONTENT}/I18n/{language}.bin')
        names = ('spells', 'spelllevels', 'spellscripts', 'spellstates', 'effects', 'monsters')
        self.__dict__.update({n: {int(k): v for k, v in raw(n).items()} for n in names})
        self.existing = {}
        for path in sorted(DATA.glob('game-*.json')):
            if path.stem != 'game-21':
                self.existing[path.stem] = json.loads(path.read_text(encoding='utf-8'))
        self.level_of = {l['id']: (l['spellId'], l['grade']) for l in self.spelllevels.values()}

    def get(self, text_id):
        return self.text.get(text_id) or ''

    # -- spells --------------------------------------------------------------
    def effect(self, e):
        z, f = e['zoneDescr'], e['m_flags']
        out = {k: e[k] for k in ('actionId', 'order', 'targetMask', 'duration', 'random', 'group',
                                 'delay', 'triggers', 'effectElement', 'value', 'diceNum',
                                 'diceSide', 'dispellable', 'effectTriggerDuration')}
        out['zone'] = [z['shape'], z['param1'], z['param2'], z['damageDecreaseStepPercent'],
                       z['maxDamageDecreaseApplyCount'], z['forcedDirection']]
        out.update(tooltip=bool(f & 1), visible=bool(f & 2), log=bool(f & 4), client=bool(f & 16))
        return out

    def level(self, l):
        out = {k: l[k] for k in ('id', 'grade', 'apCost', 'minRange', 'range',
                                 'criticalHitProbability', 'maxStack', 'maxCastPerTurn',
                                 'maxCastPerTarget', 'maxGlobalCastPerTurn', 'minCastInterval',
                                 'initialCooldown', 'globalCooldown', 'minPlayerLevel',
                                 'statesCriterion')}
        for bit, key in enumerate(('castInLine', 'castInDiagonal', 'castTestLos', 'needFreeCell',
                                   'needTakenCell', 'needFreeTrapCell', 'rangeCanBeBoosted')):
            out[key] = bool(l['m_flags'] & (1 << bit))
        out['effects'] = [self.effect(e) for e in l['effects']]
        out['criticalEffects'] = [self.effect(e) for e in l.get('criticalEffect', [])]
        return out

    def spell(self, number):
        s = self.spells[number]
        usages = sorted(s.get('boundScriptUsageData', []), key=lambda u: u['order'])
        name, link = self.get(s['nameId']), None
        pointer = re.fullmatch(r'\{\{spell,(\d+),(\d+)::(.*)\}\}', name)
        if pointer:
            name, link = pointer[3], [int(pointer[1]), int(pointer[2])]
        out = {'id': number, 'name': name, 'link': link,
               'description': self.get(s['descriptionId']), 'iconId': s['iconId'],
               'scripts': [self.spellscripts[u['scriptId']]['rawParams'] for u in usages
                           if u['scriptId'] in self.spellscripts],
               'levels': [self.level(self.spelllevels[i]) for i in s['spellLevels']]}
        if usages:
            out['scriptUsages'] = [{k: u[k] for k in ('id', 'order', 'sequenceGroup',
                                                     'areTargetsAffectedConcurrently')}
                                   for u in usages]
        return out

    # -- states, effect labels, summons ----------------------------------------
    def state(self, number):
        for data in self.existing.values():
            if str(number) in data['states']:
                return data['states'][str(number)]
        s = self.spellstates[number]
        linked = self.level_of.get(s['spellLevelId'])
        out = {'name': self.get(s['nameId']), 'icon': s['icon'], 'silent': bool(s['isSilent']),
               'link': list(linked) if linked else None}
        for key in ('preventsSpellCast', 'preventsFight', 'cantBeMoved', 'cantBePushed',
                    'cantDealDamage', 'invulnerable', 'cantSwitchPosition', 'incurable',
                    'invulnerableMelee', 'invulnerableRange', 'cantTackle', 'cantBeTackled'):
            if s.get(key):
                out[key] = True
        if s.get('displayTurnRemaining'):
            out['showsTurns'] = True
        description = self.get(s['descriptionId'])
        if description:
            out.update(described=True, description=description,
                       effects=[self.get(e['nameId']) for e in s.get('effects', [])])
        return out

    def label(self, number):
        for data in self.existing.values():
            if str(number) in data['effects']:
                return data['effects'][str(number)]
        e = self.effects[number]
        icons = {}
        for data in self.existing.values():
            for key, entry in data['effects'].items():
                icons[self.effects.get(int(key), {}).get('textIconReferenceId')] = entry.get('icon')
        return {'text': self.get(e['descriptionId']), 'element': e['elementId'],
                'bonus': e['bonusType'], 'icon': icons.get(e['textIconReferenceId'], '')}

    def summon(self, number):
        for data in self.existing.values():
            if str(number) in data['summons']:
                return data['summons'][str(number)]
        m = self.monsters[number]
        look = m['look'].strip('{}').split('|')
        stats = {'strength': 'fo', 'intelligence': 'in', 'chance': 'ch', 'agility': 'ag',
                 'wisdom': 'sa'}
        grades = []
        for g in m['grades']:
            bonus = g['bonusCharacteristics']
            start = self.level_of.get(g.get('startingSpellId'))
            grades.append({
                'grade': g['grade'], 'level': g['level'], 'life': g['lifePoints'],
                'ap': g['actionPoints'], 'mp': g['movementPoints'],
                'stats': {short: g[long] for long, short in stats.items() if g.get(long)},
                'bonus': {short: bonus[long] for long, short in
                          dict(stats, lifePoints='life').items() if bonus.get(long)},
                'startingSpell': list(start) if start else None,
                'resistances': {name.lower(): {'percent': g.get(f'reduction{name}', 0),
                                               'flat': g.get(f'reduction{name}Flat', 0)}
                                for name in ('Earth', 'Water', 'Fire', 'Air', 'Neutral')}})
        spells = []
        for spell_id, levels in zip(m['spells'], m['spellGrades']):
            spells.append({'id': spell_id,
                           'grades': [int(p.split(',')[0]) for p in levels.split(';')]})
        return {'id': number, 'name': self.get(m['nameId']), 'gfxId': int(look[0]),
                'scale': int(look[3]) / 100 if len(look) > 3 and look[3] else 1,
                'summonCost': m['summonCost'], 'grades': grades, 'spells': spells}


def build(breed):
    games = {language: Game(language) for language in LANGUAGES}
    breed_data = raw('breeds')[str(breed)] if str(breed) in raw('breeds') else raw('breeds')[breed]
    variants = {int(v['id']): v for v in raw('spellvariants').values() if v['breedId'] == breed}
    pairs = [variants[k]['spellIds'] for k in sorted(variants)]
    for language, game in games.items():
        template = game.existing[f'game-{TEMPLATE}']
        spells = {k: v for k, v in template['spells'].items()
                  if int(k) not in template['classSpellIds']}
        summons, states, effects = {}, dict(template['states']), dict(template['effects'])
        todo = [i for pair in pairs for i in pair] + list(breed_data['breedSpellsId'])
        done, skipped = set(), []
        while todo:
            number = todo.pop()
            if number in done or number not in game.spells:
                continue
            done.add(number)
            spells[str(number)] = game.spell(number)
            for level in spells[str(number)]['levels']:
                for e in level['effects'] + level.get('criticalEffects', []):
                    action, dice = e['actionId'], e['diceNum']
                    if action in game.effects:
                        effects.setdefault(str(action), game.label(action))
                    wanted_states = [e['value']] if action in STATE_EFFECTS else []
                    wanted_states += [int(t.lstrip('*')[1:]) for t in e['targetMask'].split(',')
                                      if t.lstrip('*')[:1] in ('E', 'e') and t.lstrip('*')[1:].isdigit()]
                    for state in wanted_states:
                        if state in game.spellstates:
                            states[str(state)] = game.state(state)
                            if states[str(state)].get('link'):
                                todo.append(states[str(state)]['link'][0])
                    if action in LINKS and dice:
                        todo.append(dice)
                    if action in SUMMONS and dice in game.monsters:
                        summon = game.summon(dice)
                        summons[str(dice)] = summon
                        todo += [s['id'] for s in summon['spells']]
                        todo += [g['startingSpell'][0] for g in summon['grades']
                                 if g['startingSpell']]
        scales = [int(breed_data[k].strip('{}').split('|')[3]) / 100
                  for k in ('maleLook', 'femaleLook')]
        data = dict(template, breedId=breed, playerScale=scales[0], playerScaleFemale=scales[1],
                    classSpellIds=sorted(i for pair in pairs for i in pair),
                    breedSpellIds=breed_data['breedSpellsId'], variants=pairs, initialSpells=[],
                    spells=spells, summons=summons, bombs={}, looks={}, effects=effects,
                    states=states)
        folder = DATA if language == 'fr' else C.SITE / language / 'data'
        folder.mkdir(parents=True, exist_ok=True)
        (folder / f'game-{breed}.json').write_text(
            json.dumps(data, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
        print(language, len(done), 'class spells,', len(spells), 'in all,', len(summons),
              'summons', [s['gfxId'] for s in summons.values()], 'missing:', skipped)


def check(breed):
    game = Game('fr')
    site = game.existing[f'game-{breed}']
    total = collections.Counter()
    examples = {}
    for key, want in site['spells'].items():
        if int(key) not in game.spells:
            total['spell not in game'] += 1
            continue
        got = game.spell(int(key))
        total['spells'] += 1
        for field in ('name', 'link', 'description', 'iconId', 'scripts', 'levels'):
            if want[field] != got[field]:
                total[field + ' differs'] += 1
                examples.setdefault(field, (key, str(want[field])[:200], str(got[field])[:200]))
    print(dict(total))
    for field, example in examples.items():
        print(field, example)


if __name__ == '__main__':
    if sys.argv[1] == '--check':
        check(int(sys.argv[2]))
    else:
        build(int(sys.argv[1]))
