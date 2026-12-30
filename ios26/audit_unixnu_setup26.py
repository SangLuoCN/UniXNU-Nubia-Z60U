"""Read back the actual NX721J boot container and verify the embedded setup profile."""
import argparse
import hashlib
import json
import os
import plistlib
import runpy
import struct
import tempfile
import tomllib
import zlib
from pathlib import Path
import setup_ram26 as ram
import unixnu_setup26 as seed
from firmware26 import require, sha

def verify(out):
    image=out/'boot/boot.img'
    checks=out/'checks'
    receipt=json.loads((out/'boot/verified.json').read_text())
    proof=json.loads((checks/'isolated.json').read_text())
    require(receipt['boot_sha256']==sha(image) and receipt['isolated_data'] and receipt['skip_setup']
            and proof['ufs_store'] is False and not proof['stock_app_staging_active']
            and not proof['migration_resume_active'],'Invalid Data selection receipt')
    os.environ['PATH']=str(seed.BASE/'.local-build/mtools-4.0.49')+os.pathsep+os.environ['PATH']
    nx=runpy.run_path(str(seed.BASE/'references/UEFI-Nubia-Z60U/scripts/nx721j_embedded.py'))
    data=image.read_bytes()
    raw=zlib.decompress(data[4096:4096+struct.unpack_from('<I',data,8)[0]],31)
    with tempfile.TemporaryDirectory(dir=seed.WORK) as t:
        t=Path(t);fat=t/'payload.img';fat.write_bytes(raw[0x301000:])
        require(sha(fat)==receipt['fat_sha256'],'FAT digest')
        def read(name):return nx['read_payload_file'](fat,name)
        args=tomllib.loads(read('unixnu.toml').decode())['entry'][0]['args']
        require(args==receipt['args'] and args.split().count(ram.SELECTOR)==1
                and not any(s.partition('=')[0] in {'zorn26_data_write','zorn26_retained_data_ro',
                    'sheng-data-reset'} for s in args.split()),'Unexpected Data backing')
        kernel=read('Payloads/kernel.macho')
        require(hashlib.sha256(kernel).hexdigest()==proof['kernel_sha256']==receipt['fat_members']['kernel.macho'],
                'Wrong embedded kernel')
        meta=proof['data_seed'];n=meta['encoded_bytes']
        matches=[]
        offset=0
        while True:
            offset=kernel.find(b'DBRDISK1',offset)
            if offset<0:break
            if hashlib.sha256(kernel[offset:offset+n]).hexdigest()==ram.SEED_SHA:matches.append(offset)
            offset+=1
        require(len(matches)==1 and ram.SEED_SHA==receipt['data_ramdisk_sha256']==meta['encoded_sha256']
                and ram.MARKER in kernel and b'NX721J BUDDY ' not in kernel, 'Unexpected compiled test profile')
        dbr=kernel[matches[0]:matches[0]+n]
        hfs=t/'embedded.hfsx'
        require(seed.unpack(runpy.run_path(str(seed.CODEC)),dbr,hfs)==meta['sha256'],'Seed identity')
        entries=seed.template(t);seed.owners(hfs,entries,apply=False)
        actual={}
        with seed.mac_root.image(hfs,t/'readback',raw=True) as dev:
            uuid=seed.uuid(dev)
            for name,expected in seed.official().items():
                p=t/'readback'/seed.PREF/(name+'.plist')
                raw_plist=p.read_bytes()
                require(raw_plist.startswith(b'bplist00') and raw_plist==entries[seed.PREF+p.name][3],
                        'Embedded preference differs: '+name)
                actual[name]=plistlib.loads(raw_plist)
                require(actual[name]==expected and 'ForceNoBuddy' not in actual[name],'Extra setup state')
            for name in seed.DIRS:
                p=t/'readback'/name
                require(p.is_dir() and not p.is_symlink(),'Missing container '+name)
            require((t/'readback/.zorn26-template-v1').read_bytes()==b'K80 23G90 Data v1\n','Template stamp')
        require(sha(seed.BASE_SEED)==seed.PIN,'Original Data seed changed')
    return dict(boot_sha256=sha(image),kernel_sha256=proof['kernel_sha256'],selector=ram.SELECTOR,
                matched_seeds=len(matches),packed_sha256=ram.SEED_SHA,identity=meta['sha256'],
                uuid=uuid,domains=actual,containers=seed.DIRS,entries=len(entries)+1,
                original_seed_unchanged=True,physical_data_selected=False,hardware_validated=False)

if __name__=='__main__':
    os.umask(0o077)
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('out',type=Path)
    args=parser.parse_args();print(json.dumps(verify(args.out.resolve()),indent=2))
