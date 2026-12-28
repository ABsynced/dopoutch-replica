"""Save this folder to the private GitHub repo in small pieces, and retry until it is done.

Started by save_to_github.bat. Exit code 0: finished. 2: needs you. Anything else: started again.
"""
import collections
import ctypes
import datetime
import os
import pathlib
import subprocess
import sys
import time
import urllib.error
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
OWNER, REPO = 'ABsynced', 'dopoutch-replica'
URL = os.environ.get('SAVE_TEST_URL') or f'https://github.com/{OWNER}/{REPO}.git'
PIECE = int(os.environ.get('SAVE_TEST_PIECE', 60_000_000))  # bytes of files in one upload
WAIT = [float(os.environ['SAVE_TEST_WAIT'])] if 'SAVE_TEST_WAIT' in os.environ else [10, 20, 40, 60, 120]
# Trying again cannot help with these.
NEEDS_YOU = {
    'exceeds github': 'A file is larger than GitHub allows (100 MB).',
    'permission to': f'You are signed in with an account that cannot write to {OWNER}/{REPO}.',
    'non-fast-forward': 'The repo on GitHub has changes this folder does not have.',
    'fetch first': 'The repo on GitHub has changes this folder does not have.',
    'over its data quota': 'The GitHub storage limit is reached.',
}


def say(text):
    print(text, flush=True)
    with open(ROOT / 'upload_log.txt', 'a', encoding='utf-8') as log:
        log.write(f'{datetime.datetime.now():%Y-%m-%d %H:%M:%S}  {text}\n')


def stop(text):
    say('STOPPED: ' + text)
    sys.exit(2)


def git(*words, data=None, check=True):
    done = subprocess.run(['git', *words], cwd=ROOT, input=data, capture_output=True)
    if check and done.returncode:
        raise RuntimeError(f'git {words[0]}: ' + done.stderr.decode('utf-8', 'replace').strip()[-400:])
    return done.stdout


def is_private():
    """True, or None when GitHub cannot be reached. Stops when the repo is public."""
    if 'SAVE_TEST_URL' in os.environ:
        return True
    ask = urllib.request.Request(URL + '/info/refs?service=git-upload-pack',
                                 headers={'User-Agent': 'git/2.40'})
    try:
        urllib.request.urlopen(ask, timeout=30).close()
    except urllib.error.HTTPError as error:
        return True if error.code in (401, 404) else None
    except OSError:
        return None
    stop(f'{OWNER}/{REPO} is PUBLIC. Make it private in its GitHub settings first.')


def push():
    """Push once, showing the progress. Returns '' or the last words of git."""
    process = subprocess.Popen(['git', 'push', '--progress', '-u', 'origin', 'main'], cwd=ROOT,
                               stderr=subprocess.PIPE, stdout=subprocess.DEVNULL)
    tail = b''
    while True:
        part = process.stderr.read1(4096)
        if not part:
            break
        sys.stderr.write(part.decode('utf-8', 'replace'))
        sys.stderr.flush()
        tail = (tail + part)[-3000:]
    if process.wait() == 0:
        return ''
    lines = tail.decode('utf-8', 'replace').replace('\r', '\n').split('\n')
    return ' | '.join(l.strip() for l in lines if l.strip() and '%' not in l)[-500:] or 'no message'


def push_until_done():
    attempt = 0
    while True:
        problem = push() if is_private() else 'GitHub cannot be reached'
        if not problem:
            return
        for sign, advice in NEEDS_YOU.items():
            if sign in problem.lower():
                stop(f'{advice} (git said: {problem})')
        wait = WAIT[min(attempt, len(WAIT) - 1)]
        attempt += 1
        say(f'Upload broke off: {problem}')
        say(f'Trying again in {wait} seconds (attempt {attempt + 1}). You can leave this window open.')
        time.sleep(wait)


def prepare():
    if not (ROOT / '.git').exists():
        git('init', '-b', 'main')
    lock = ROOT / '.git/index.lock'
    if lock.exists():
        running = subprocess.run(['tasklist', '/fi', 'imagename eq git.exe'], capture_output=True).stdout \
            if os.name == 'nt' else b''
        if b'git.exe' in running:
            raise RuntimeError('another git is still running in this folder')
        lock.unlink()
    for key, value in {'core.autocrlf': 'false', 'core.longpaths': 'true', 'gc.auto': '0',
                       'http.postBuffer': '524288000', 'http.version': 'HTTP/1.1',
                       # Give up on a frozen connection after 2 minutes instead of hanging.
                       'http.lowSpeedLimit': '1000', 'http.lowSpeedTime': '120'}.items():
        git('config', key, value)
    if not git('config', 'user.name', check=False).strip():
        git('config', 'user.name', OWNER)
    if not git('config', 'user.email', check=False).strip():
        git('config', 'user.email', f'{OWNER}@users.noreply.github.com')
    if not git('remote', check=False).strip():
        git('remote', 'add', 'origin', URL)
    # A large save that never arrived is taken apart. The files themselves are not touched.
    if git('rev-parse', '--verify', '-q', 'origin/main', check=False).strip():
        changed = git('diff', '--name-only', '-z', '--diff-filter=d', 'origin/main', 'HEAD').split(b'\0')
        size = sum((ROOT / os.fsdecode(n)).stat().st_size for n in changed
                   if n and (ROOT / os.fsdecode(n)).is_file())
        if size > 2 * PIECE:
            say(f'Splitting an unsent save of {size / 1e6:.0f} MB into small pieces.')
            git('reset', '-q', '--soft', 'origin/main')
    if git('rev-parse', '--verify', '-q', 'HEAD', check=False).strip():
        git('reset', '-q')


def pieces():
    """Lists of changed, new and deleted files, each about PIECE bytes."""
    names = [r[3:] for r in git('status', '--porcelain', '-z', '-uall', '--no-renames').split(b'\0') if r]
    names.sort()
    part, size = [], 0
    for name in names:
        path = ROOT / os.fsdecode(name)
        bytes_ = path.stat().st_size if path.is_file() else 0
        if part and size + bytes_ > PIECE:
            yield part, size
            part, size = [], 0
        part.append(name)
        size += bytes_
    if part:
        yield part, size


def main():
    os.environ['GIT_LITERAL_PATHSPECS'] = '1'
    if os.name == 'nt':
        # Keep the PC awake while this window runs (the screen may still turn off).
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000001)
    say('--- start')
    try:
        git('--version')
    except FileNotFoundError:
        stop('Git is not installed: https://git-scm.com/download/win')
    prepare()
    todo = list(pieces())
    total = sum(size for _, size in todo)
    if git('rev-parse', '--verify', '-q', 'HEAD', check=False).strip():
        push_until_done()  # anything saved earlier but not sent yet
    say(f'{len(todo)} pieces to upload, {total / 1e6:.0f} MB of files')
    sent = 0
    for number, (names, size) in enumerate(todo, 1):
        say(f'Piece {number} of {len(todo)}: {len(names)} files, {size / 1e6:.0f} MB')
        git('add', '-A', '--pathspec-from-file=-', '--pathspec-file-nul', data=b'\0'.join(names))
        if git('diff', '--cached', '--name-only', '-z'):
            kinds = collections.Counter(os.fsdecode(n).split('/')[1] if n.count(b'/') > 1 else 'main folder'
                                        for n in names)
            git('commit', '-q', '-m', f'Save {kinds.most_common(1)[0][0]} ({number} of {len(todo)})')
        push_until_done()
        sent += size
        say(f'Uploaded {100 * sent / total if total else 100:.0f}%')
    say(f'DONE. Everything is saved at https://github.com/{OWNER}/{REPO}')


if __name__ == '__main__':
    try:
        main()
    except RuntimeError as problem:
        say(f'Problem: {problem}')
        sys.exit(1)
