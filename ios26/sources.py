"""Fetch public, pinned sources into a local build cache. Never update a user checkout."""
import json
import os
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
K80 = '5dcfaf8675d7f7a7b390c3e0f3d5b91f9bf3a8ee'
PROFILE = 'ios-26.6.2-23G90'
KEYS = {'xnu': 'xnu', 'hfs': 'hfs', 'hakios': 'hakios-arm64e-dada',
        'availability': 'AvailabilityVersions', 'libdispatch': 'libdispatch',
        'libpthread': 'libpthread', 'iostorage': 'IOStorageFamily'}


def checkout(dst, url, commit):
    if not url.startswith('https://github.com/') or len(commit) != 40:
        raise ValueError('Require exact GitHub revision')
    dst = dst.resolve()
    def git(*args):
        return subprocess.check_output(['git', '-C', str(dst), *args], text=True).strip()
    if not dst.exists():
        dst.mkdir(parents=True)
        git('init', '--quiet')
    if (not (dst/'.git').is_dir() or Path(git('rev-parse', '--show-toplevel')).resolve() != dst
            or git('status', '--porcelain')):
        raise ValueError(f'Expected clean, dedicated cache at {dst}')
    if not git('rev-parse', '--revs-only', 'HEAD'):
        git('fetch', '--depth=1', '--no-tags', url, commit)
        git('checkout', '--quiet', '--detach', 'FETCH_HEAD')
    if git('rev-parse', 'HEAD') != commit:
        raise ValueError(f'Move old checkout aside. Expected {dst} at {commit}')
    print('PASS', dst.name, commit, flush=True)
    return dst


def reference(cache):
    ref = checkout(cache/'UniXNU-zorn', 'https://github.com/kerrinz/UniXNU-zorn.git', K80)
    spec = json.loads((ref/'profiles/os'/PROFILE/'from-scratch-upstreams.json').read_text())
    pins = spec['upstreams']
    if spec['os_profile'] != PROFILE or pins['xnu']['commit'] != 'ac9718fb1af618d5ce8678d0dc6e8a58f252216f':
        raise ValueError('Unexpected profile or XNU version')
    return ref, pins


def fetch(cache, pins, keys=KEYS):
    return {k: checkout(cache/KEYS[k], pins[KEYS[k]]['url'], pins[KEYS[k]]['commit']) for k in keys}


def prepare(k, up, out):
    import runpy
    if (out/'xnu-src').exists():
        raise FileExistsError(out/'xnu-src')
    # git apply in the copied source tree must not discover the device repository.
    old = os.environ.get('GIT_CEILING_DIRECTORIES')
    os.environ['GIT_CEILING_DIRECTORIES'] = str(out.resolve())
    try:
        k['stage_prepare'](up, out)
    finally:
        if old is None:
            os.environ.pop('GIT_CEILING_DIRECTORIES', None)
        else:
            os.environ['GIT_CEILING_DIRECTORIES'] = old
    runpy.run_path(str(HERE/'mark.py'), init_globals={'prepared_xnu': out/'xnu-src'})
