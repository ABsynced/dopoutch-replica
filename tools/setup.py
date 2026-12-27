"""Build D:\\DoPoutch\\site: the grab, the cache, then every game file still missing.

Run once:  python -I setup.py <grab-site-folder> <cache-folder>
Run again to retry failed files (the two folders are then optional).
Equipment, cosmetic and pet graphics are skipped unless the example build uses them.
"""
import concurrent.futures
import json
import pathlib
import re
import shutil
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
SITE = ROOT / 'site'
ORIGIN = 'https://dopoutch.fr'
LANGUAGES = ('', 'en/', 'es/')
TYPES = r'(?:js|css|json|webp|png|svg|jpg|ico|ogg|ttf|woff2|html|webmanifest)'


def copy_local(grab, cache):
    # The grab saves some files as name__hash.ext; store them under name.ext, newest wins.
    for source in sorted(grab.rglob('*'), key=lambda f: f.stat().st_mtime):
        if source.is_file() and '_ext' not in source.parts and source.suffix != '.php':
            relative = source.relative_to(grab)
            name = re.sub(r'__[0-9a-f]{8}(?=\.\w+$)', '', relative.name)
            target = SITE / relative.with_name(name)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, target)
    shutil.copytree(cache, SITE, dirs_exist_ok=True, ignore=shutil.ignore_patterns('*.part'))


def get(relative, version=None):
    """Download one file unless present. Returns '' on success, else the reason."""
    target = SITE / relative
    if target.is_file():
        return ''
    url = ORIGIN + '/' + urllib.parse.quote(relative) + (f'?v={version}' if version else '')
    request = urllib.request.Request(url, headers={'User-Agent': 'local-cache/1.0'})
    reason = ''
    for attempt in range(4):
        try:
            with urllib.request.urlopen(request, timeout=60) as reply:
                kind = reply.headers.get_content_type()
                body = reply.read()
            if kind == 'text/html' and target.suffix != '.html':
                return 'web page instead of the file'
            target.parent.mkdir(parents=True, exist_ok=True)
            partial = target.with_name(target.name + '.part')
            partial.write_bytes(body)
            partial.replace(target)
            return ''
        except urllib.error.HTTPError as error:
            reason = f'HTTP {error.code}'
            if error.code in (403, 404):
                return reason
            time.sleep(5 * (attempt + 1))
        except OSError as error:
            reason = str(error)
            time.sleep(2 * (attempt + 1))
    return reason


def load(relative):
    return json.loads((SITE / relative).read_text(encoding='utf-8'))


def download(wanted, label):
    todo = {name: v for name, v in wanted.items() if not (SITE / name).is_file()}
    print(f'{label}: {len(todo)} to download of {len(wanted)}', flush=True)
    failed = {}
    with concurrent.futures.ThreadPoolExecutor(6) as pool:
        jobs = {pool.submit(get, name, v): name for name, v in todo.items()}
        for done, job in enumerate(concurrent.futures.as_completed(jobs), 1):
            if job.result():
                failed[jobs[job]] = job.result()
            # Mostly refusals means the site is blocking us: stop asking.
            if sum(r == 'HTTP 403' for r in failed.values()) >= 20:
                pool.shutdown(cancel_futures=True)
                sys.exit('The site refuses these downloads (HTTP 403). Stopped.')
            if done % 1000 == 0:
                size = sum(f.stat().st_size for f in SITE.rglob('*') if f.is_file())
                print(f'  {done}/{len(todo)}, {len(failed)} failed, site {size >> 20} MB', flush=True)
    return failed


def unused_graphics():
    """Skins, pets and icons of equipment the example build does not wear."""
    items = load('data/items.json')
    build = load('data/stuff-accueil-exemple.json')
    worn = {str(i) for i in build['stuff']['stuffItem'].values()}
    worn |= {str(i['id']) for i in build.get('items', [])}
    worn |= {str(c.get('id') if isinstance(c, dict) else c) for c in build.get('cloths') or []}
    catalogue = dict(items)
    for name in ('data/apparat.json', 'data/apparat-plus.json'):
        for key, value in load(name).items():
            if isinstance(value, dict):
                catalogue.setdefault(key, value)
    skins, pets, keep_skins, keep_pets = set(), set(), set(), set()
    for key, item in catalogue.items():
        for field, every, kept in (('skin', skins, keep_skins), ('pet', pets, keep_pets)):
            if field in item:
                every.add(str(item[field]))
                if key in worn:
                    kept.add(str(item[field]))
    # Class heads and bodies are always needed, even when an item shares the skin.
    for breed in load('data/appearances.json').values():
        keep_skins |= {str(entry[1]) for sex in breed['heads'] for entry in sex}
    icons = {str(items[i]['icon']) for i in worn if i in items}
    return skins - keep_skins, keep_pets, icons


def main():
    if len(sys.argv) == 3:
        copy_local(pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2]))
    versions = load('versions.json')

    source = next(SITE.glob('assets/assetVersions-*.js')).read_text(encoding='utf-8')
    localised = re.search(r'new Set\(`([^`]+)`', source).group(1).split(',')
    data = {n: v for n, v in versions.items() if n.startswith('data/') and not n.endswith('/')}
    data.update({n: versions.get(n) for n in localised})
    data.update({lang + n: versions.get(n) for n in localised for lang in LANGUAGES})
    failed = download(data, 'data')

    skipped_skins, keep_pets, icons = unused_graphics()
    wanted = {}
    for name, version in versions.items():
        if name.endswith('/'):
            continue
        skin = re.match(r'anim[^/]*/skin-(\d+)[-.]', name)
        pet = re.match(r'anim[^/]*/pet-(\d+)[-.]', name)
        if (skin and skin.group(1) in skipped_skins) or (pet and pet.group(1) not in keep_pets):
            continue
        wanted[name] = version
    wanted.update({f'ui/items/{icon}.webp': versions.get('ui/items/') for icon in icons})
    failed.update(download(wanted, 'game files'))

    # Code chunks, styles and fixed paths that only the pages themselves name.
    seen, tried = set(), set()
    while True:
        extra = {}
        for page in [f for f in SITE.rglob('*') if f.suffix in ('.js', '.css', '.html')]:
            if page in seen:
                continue
            seen.add(page)
            text = page.read_text(encoding='utf-8', errors='ignore')
            for name in re.findall(r'(?:\./|assets/)([\w-]+(?:\.[\w-]+)*\.(?:js|css))\b', text):
                extra['assets/' + name] = None
            for name in re.findall(r'[\'"`(]/?((?:ui|fonts|audio|data|maps|anim)/[\w./-]+\.' + TYPES + r')\b', text):
                extra[name] = versions.get(name)
        extra = {n: v for n, v in extra.items() if n not in tried and not (SITE / n).is_file()}
        if not extra:
            break
        tried |= set(extra)
        failed.update(download(extra, 'files named by pages'))

    failed = {n: r for n, r in failed.items() if not (SITE / n).is_file()}
    (ROOT / 'tools' / 'failed.txt').write_text(
        ''.join(f'{n} : {r}\n' for n, r in sorted(failed.items())), encoding='utf-8')
    files = [f for f in SITE.rglob('*') if f.is_file()]
    print(f'done: {len(files)} files, {sum(f.stat().st_size for f in files) >> 20} MB, {len(failed)} failed')


if __name__ == '__main__':
    main()
