"""Build every missing class, spell effect and interface image from the local Dofus install.

  python build_all.py

Adds files only: a class or effect that already has its json is skipped.
"""
import json
import re
import traceback

import convert_breed
import convert_fx
import fill_images

SITE = convert_fx.SITE


def missing(pattern):
    manifest = json.loads((SITE / 'versions.json').read_text(encoding='utf-8'))
    manifest = manifest.get('files', manifest)
    found = (re.fullmatch(pattern, n.lstrip('/')) for n in manifest)
    return sorted((int(m[1]) for m in found if m and not (SITE / m[0]).exists()))


def attempt(label, job, failures):
    try:
        job()
    except Exception as error:  # keep building the rest, report at the end
        traceback.print_exc()
        failures.append(f'{label}: {type(error).__name__}: {error}')


def main():
    failures = []
    attempt('images', fill_images.main, failures)
    for breed in missing(r'anim/breed-(\d+)\.json'):
        print('== class', breed, flush=True)
        attempt(f'class {breed}', lambda: convert_breed.main(
            str(breed), str(SITE / f'anim/breed-{breed}.json'), f'gen-breed-{breed}'), failures)
    effects = missing(r'anim/fx-(\d+)\.json')
    print('== effects', len(effects), flush=True)
    for number in effects:
        attempt(f'effect {number}', lambda: convert_fx.write([str(number)]), failures)
    # A class without English or Spanish data cannot start there: use the French file.
    for data in (SITE / 'data').glob('game-*.json'):
        for language in ('en', 'es'):
            copy = SITE / language / 'data' / data.name
            if not copy.exists():
                copy.parent.mkdir(parents=True, exist_ok=True)
                copy.write_bytes(data.read_bytes())
    print('== finished,', len(failures), 'failures')
    for line in failures:
        print(' ', line)


if __name__ == '__main__':
    main()
