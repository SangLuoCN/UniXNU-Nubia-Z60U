"""Reuse a local unmodified 23G90 IPSW. Never download an IPSW or take a disk path."""
import hashlib
import json
import os
from pathlib import Path
import plistlib
import tempfile
import zipfile

LOCK = json.loads(Path(__file__).with_name('ipsw.json').read_text())
NAME = LOCK['filename']


def digest(path):
    with path.open('rb') as src:
        return hashlib.file_digest(src, 'sha256').hexdigest()


def stage(path, work, *, verify_archives_only=False):
    if not path.is_file() or path.stat().st_size != LOCK['bytes']:
        raise ValueError(f'Expected local {NAME} ({LOCK["bytes"]} bytes) at {path}')
    print('Verifying IPSW SHA-256', path, flush=True)
    if digest(path) != LOCK['sha256']:
        raise ValueError('IPSW checksum mismatch')
    dest = work / 'ipsw-volumes'
    dest.mkdir(exist_ok=True, parents=True)
    with zipfile.ZipFile(path) as z:
        if len(set(z.namelist())) != len(z.namelist()):
            raise ValueError('Duplicate member')
        bm = plistlib.loads(z.read('BuildManifest.plist'))
        bi = bm['BuildIdentities'][0]
        if (bm['ProductVersion'], bm['ProductBuildVersion'], bm['SupportedProductTypes'],
                bi['Info']['DeviceClass'], int(bi['ApChipID'], 0), int(bi['ApBoardID'], 0)) != (
                    '26.6.2', '23G90', ['iPhone18,1'], 'v53ap', 0x8150, 12):
            raise ValueError('Unexpected donor identity')
        for key, r in LOCK['components'].items():
            entry = bi['Manifest'][key]['Info']['Path']
            if entry != r['member'] or z.getinfo(entry).file_size != r['bytes']:
                raise ValueError(key)
            target = dest / Path(entry).name
            if verify_archives_only and entry.endswith('.aea'):
                with z.open(entry) as stream:
                    if hashlib.file_digest(stream, 'sha256').hexdigest() != r['sha256']:
                        raise ValueError(key + ' archive checksum mismatch')
                print('PASS', key, entry, 'verified inside IPSW', flush=True)
                continue
            if target.exists():
                if not target.is_file() or target.is_symlink() or digest(target) != r['sha256']:
                    raise ValueError(f'Existing component differs. Move it aside before retrying: {target}')
            else:
                with tempfile.TemporaryDirectory(dir=dest) as tmp:
                    part = Path(tmp)/target.name
                    h = hashlib.sha256()
                    with z.open(entry) as src, part.open('xb') as dst:
                        while chunk := src.read(8 << 20):
                            dst.write(chunk)
                            h.update(chunk)
                    if h.hexdigest() != r['sha256'] or part.stat().st_size != r['bytes']:
                        raise ValueError(key + ' checksum mismatch')
                    os.link(part, target)
            print('PASS', key, target.name, flush=True)
    return dest
