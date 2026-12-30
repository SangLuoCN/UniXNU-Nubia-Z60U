"""Provision a new, offline 23G90 HFSX Data seed with UniXNU's five preference domains."""
import argparse
import ast
import json
import os
import plistlib
import runpy
import stat
import struct
import subprocess
import tempfile
from pathlib import Path, PurePosixPath

import data_seed
import hfsmeta26
import mac_root
from firmware26 import require, sha, revision
import sources

BASE = Path(__file__).resolve().parents[3]
CORE = BASE / 'references/UniXNU'
K80 = BASE / 'references/UniXNU-zorn'
PATCH = K80 / 'patches/storage/ios26-unixnu-ramblock'
BASE_SEED = BASE / 'Z60U-output/NX721J-23G90-Data-host/data/seed.dbrdisk'
ROOT = BASE / 'Z60U-output/NX721J-iOS26.6.2/root/ios26-root.hfsx'
WORK = BASE / '.local-build/nx26/unixnu-setup26'
PIN = '3fc25a8df5a044c3cac30b594a61b448c812d329ca3ff2c6c6634612f1edceb4'
SKEL = '82df4abc84b6dbe798f84960ba500774eb1215a855d1e84e7a61bb76d4a9dfe3'
VOLUME = '862D8079-D6DB-3125-BEDC-448CC49A140A'
BUILD, VERSION = '23G90', '26.6.2'
PREF = 'mobile/Library/Preferences/'
DIRS = ('containers/Bundle', 'containers/Data/System', 'containers/Shared/SystemGroup', 'containers/Temp')
SEED_TOOL = CORE / 'scripts/seed-data-skip-setup.py'
CODEC = CORE / 'drivers/DarwinBoot/Test/packed_ramdisk.py'


def official():
    require(revision(CORE) == 'd1559e69a1c181e68ecfe70a721bc0a436caf2e7'
            and sha(SEED_TOOL) == '615111548cff9dafbbf8e878709f42ca0c688dab75e74a7838088db71df5e004'
            and sha(CODEC) == 'a216e05921c985d48339157146285bdddf4757bc8219cea0edf9377d16aac917',
            'UniXNU seed tool or codec changed')
    # Only evaluate the five pinned preference literals. No upstream CLI, mounts or fixed build.
    result = {}
    for node in ast.walk(ast.parse(SEED_TOOL.read_text())):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == 'merge_pref':
            name = ast.literal_eval(node.args[1])
            result[name] = eval(compile(ast.Expression(node.args[2]), str(SEED_TOOL), 'eval'),
                                {'__builtins__': {}, 'BUILD': BUILD, 'VERSION': VERSION})
    require(len(result) == 5 and len(result['com.apple.purplebuddy.notbackedup']) == 7,
            'Unexpected setup domain count')
    return result


def merge(before, values):
    """Retain additional nested values, especially migration results and other watchdog entries."""
    require(type(before) is dict, 'Preference root is not a dictionary')
    out = dict(before)
    for k, v in values.items():
        if isinstance(v, dict):
            out[k] = merge(out.get(k, {}), v)
        else:
            if k in ('LastSystemVersion', 'buildVersion', 'SyntheticDidUpgrade') and k in out:
                require(type(v) is type(out[k]) and out[k] == v, 'Existing migration state conflicts')
            out[k] = v
    return out


def unpack(codec, blob, raw):
    size, pieces = codec['regions'](blob)
    require(size == 4 << 30, 'Wrong logical size')
    with raw.open('xb') as f:
        f.truncate(size)
        for start, data in pieces:
            f.seek(start)
            f.write(data)
    return data_seed.storage_id(size, pieces).hex()


def uuid(device):
    info = plistlib.loads(subprocess.check_output(['diskutil','info','-plist',device]))
    require(info['VolumeUUID'].upper() == VOLUME, 'Data UUID changed')
    return info['VolumeUUID']


def template(tmp):
    entries = {}
    def add(name, mode, uid, gid, value=None):
        require(name and not name.startswith('/') and '..' not in PurePosixPath(name).parts
                and name not in entries, 'Bad template path ' + name)
        entries[name] = (mode, uid, gid, value)
    root = tmp/'root'
    with mac_root.image(ROOT, root, raw=True):
        ver = plistlib.loads((root/'System/Library/CoreServices/SystemVersion.plist').read_bytes())
        require((ver['ProductBuildVersion'], ver['ProductVersion']) == (BUILD, VERSION), 'OS mismatch')
        skel = root/'redwood/etc/var.skel'
        require(sha(skel) == SKEL, 'Unexpected root template')
        for row in skel.read_text().splitlines():
            if row.startswith('#'): continue
            f = row.split('\t')
            name = str(PurePosixPath(f[2] if f[0]=='l' else f[4]).relative_to('/private/var'))
            if f[0]=='l':
                add(name, 0o777, 0, 0, f[1])
            else:
                require(f[0] in ('d','f'), 'Unexpected entry type')
                value = None if f[0]=='d' else mac_root.local_path(root/'redwood',f[5].lstrip('/')).read_bytes()
                add(name, int(f[1],8), int(f[2]), int(f[3]), value)
    extra = json.loads((PATCH/'session-directories.json').read_text())['selected_missing_directories']
    for path in (*extra, *DIRS, 'keybags/backup','PersonaVolumes','mobile/Containers','mobile/Documents','mobile/tmp'):
        for n in (*reversed(PurePosixPath(path).parents),PurePosixPath(path)):
            if str(n) == '.': continue
            require(str(n) not in entries or entries[str(n)][3] is None, 'Directory collision')
            entries.setdefault(str(n), (0o755,0,0,None))
    for path in ('db/diagnostics/.migrated','db/diagnostics/timesync/.migrated','db/uuidtext/.migrated'):
        add(path,0o644,272,272,b'')
    add('db/com.apple.xpc.launchd/disabled.migrated',0o644,0,0,b'')
    add('.zorn26-template-v1',0o600,0,0,b'K80 23G90 Data v1\n')
    for domain, values in official().items():
        name=PREF+domain+'.plist'
        before=plistlib.loads(entries[name][3]) if name in entries else {}
        data=plistlib.dumps(merge(before,values),fmt=plistlib.FMT_BINARY)
        entries[name]=(0o600,501,501,data)
    return entries


def populate(mount, entries):
    for name,(mode,uid,gid,data) in sorted(entries.items(),key=lambda item:(item[1][3] is not None,item[0].count('/'))):
        p=mount/name
        require(not p.is_symlink() and not p.exists(), 'Nonempty Data input: '+name)
        if data is None: p.mkdir()
        elif isinstance(data,str): p.symlink_to(data)
        else:
            with p.open('xb') as f: f.write(data)


def owners(raw, entries, *, apply):
    # Same detached catalog verification as the NX721J root builder, scoped to our temporary Data.
    require(raw.is_relative_to(WORK) and raw.is_file() and not raw.is_symlink()
            and raw.stat().st_size == 4<<30, 'Not a private local seed')
    with raw.open('r+b' if apply else 'rb') as f:
        seen=set()
        expected={hfsmeta26.key(n):value for n,value in entries.items()}
        require(len(expected)==len(entries),'Unicode collision')
        expected['']=(0o755,0,0,None)  # Session validation requires root:wheel on /private/var.
        names={1:''}
        for parent,name,cnid,typ,perm,_,pos in hfsmeta26.catalog(f,volume_blocks=1<<20):
            path = '' if cnid==2 else (names[parent]+'/'+name).lstrip('/')
            if typ==1: names[cnid]=path
            if path not in expected: continue
            mode,uid,gid,value=expected[path]
            kind=stat.S_IFDIR if value is None else stat.S_IFLNK if isinstance(value,str) else stat.S_IFREG
            require(stat.S_IFMT(perm[4])==kind and path not in seen,'Type or catalog conflict '+path)
            seen.add(path)
            want=struct.pack('>IIBBH',uid,gid,perm[2],perm[3],kind|mode)
            if apply:
                f.seek(pos)
                require(f.read(12)==struct.pack('>IIBBH',*perm[:5]),'Catalog record changed')
                f.seek(pos);f.write(want)
            else:
                require(want==struct.pack('>IIBBH',*perm[:5]),'Metadata mismatch '+path)
        require(seen==set(expected), 'Missing records '+str(sorted(set(expected)-seen)[:4]))
        if apply: f.flush();os.fsync(f.fileno())


def build(out):
    require(revision(K80)==sources.K80 and sha(BASE_SEED)==PIN, 'K80 input changed')
    require(out.parent==WORK and not out.exists(), 'Choose a fresh, isolated output name')
    codec=runpy.run_path(str(CODEC))
    out.mkdir(mode=0o700)
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        tmp=Path(tmp);raw=tmp/'fresh.hfsx';mount=tmp/'data'
        original=unpack(codec,BASE_SEED.read_bytes(),raw)
        entries=template(tmp)
        print('Template',len(entries),'entries',flush=True)
        with mac_root.image(raw,mount,raw=True,write=True) as dev:
            uuid(dev)
            populate(mount,entries)
        owners(raw,entries,apply=True)
        packed=out/'data-skip-setup-23G90.dbr'
        meta=codec['pack'](raw,packed)
        check=tmp/'readback.hfsx'
        identity=unpack(codec,packed.read_bytes(),check)
        require(identity==meta['sha256'] and identity!=original and sha(packed)==meta['encoded_sha256'],
                'Packed seed identity mismatch')
        require(sha(raw)==sha(check),'4 GiB logical readback mismatch')
        owners(check,entries,apply=False)
        with mac_root.image(check,raw=True) as dev:
            log=subprocess.check_output(['/sbin/fsck_hfs','-fn',dev],stderr=subprocess.STDOUT)
            (out/'fsck.log').write_bytes(log)
        with mac_root.image(check,tmp/'verify',raw=True,owners=False) as dev:
            uuid(dev)
            for name,(mode,uid,gid,data) in entries.items():
                if data is None:continue
                p=tmp/'verify'/name
                if isinstance(data,str):require(os.readlink(p)==data,'Symlink changed')
                else:require(p.read_bytes()==data,'File readback mismatch '+name)
        require(sha(BASE_SEED)==PIN,'Base modified')
        result=dict(build=BUILD,version=VERSION,skip_setup=True,volume_uuid=VOLUME,
                    base_sha256=PIN,base_identity=original,data_ramdisk_sha256=sha(packed),
                    output=meta,logical_sha256=sha(check),template_sha256=SKEL,
                    profiles=official(),directories={n:entries[n][:3] for n in DIRS},
                    entries_verified=len(entries)+1,data_mount_owner=[0,0],reference=revision(CORE),tool_sha256=sha(SEED_TOOL),
                    fsck=True,round_trip_verified=True,device_access=False,persistent_overlay_reusable=False)
        (out/'seed.json').write_text(json.dumps(result,indent=2)+'\n')
        print('PASS fresh 23G90 Data',meta,flush=True)


if __name__=='__main__':
    os.umask(0o077)
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('name')
    args=parser.parse_args()
    WORK.mkdir(exist_ok=True)
    build((WORK/args.name).resolve())
