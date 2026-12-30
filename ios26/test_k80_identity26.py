"""Compare the final 23G90 K80-profile boot to the exact RAM1 device trial."""
from pathlib import Path
import copy
import hashlib
import json
import os
import runpy
import struct
import subprocess
import sys
import tempfile
import tomllib
import zlib

import check_interrupts
import gpu_prepare26
import k80_identity26 as profile
import platform26
import trial26
import tree26
from test_trial_inputs26 import expect_rejection

BASE=Path(__file__).resolve().parents[3]
REF=BASE/'references/UniXNU-zorn'
LAB=BASE/'.local-build/nx26'
RAM1=LAB/'r10-migration1/iphone-display1/NX721J-23G90-R10-UniXNU-ramlog1'
PACK=runpy.run_path(str(BASE/'references/UEFI-Nubia-Z60U/scripts/nx721j_embedded.py'))
ADT=runpy.run_path(str(REF/'scripts/build-zorn-ios26-adt.py'))


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def read_image(out):
    meta=trial26.read(out/'boot/verified.json')
    img=(out/'boot/boot.img').read_bytes()
    assert sha(img)==meta['boot_sha256']
    raw=zlib.decompress(img[4096:4096+struct.unpack_from('<I',img,8)[0]],31)
    assert sha(raw[0x301000:])==meta['fat_sha256']
    with tempfile.TemporaryDirectory(dir=LAB) as t:
        fat=Path(t)/'read.img'
        fat.write_bytes(raw[0x301000:])
        payload={key:PACK['read_payload_file'](fat,'Payloads/'+key) for key in meta['fat_members']}
        assert {k:sha(v) for k,v in payload.items()}==meta['fat_members']
        menu=tomllib.loads(PACK['read_payload_file'](fat,'unixnu.toml').decode())
        assert menu['entry'][0]['args']==meta['args']
    return payload,meta,sha(raw[4096:0x301000])


def flatten(tree):
    return {(p or '/',key):v for p,node in tree.items() for key,v in node.items()}


def encode(node):
    return ADT['encode_node'](node[0],[encode(child) for child in node[1]])


def main(out):
    os.environ['PATH']=str(BASE/'.local-build/mtools-4.0.49')+os.pathsep+os.environ['PATH']
    old,prior,old_fd=read_image(RAM1)
    cur,meta,fd=read_image(out)
    assert prior['boot_sha256']=='744066589d0083427687a69313605921d5ada86fded5da2f5081dd3bc2a5047e'
    assert prior['ram_trace']['absolute_lba']+512==meta['ram_trace']['absolute_lba']==122170624
    assert meta['ram_trace']['profile']=='RAM2' and prior['trace']['trial_id']!=meta['trace']['trial_id']
    assert old_fd==fd and old['kernel.macho.trustcache']==cur['kernel.macho.trustcache']
    for k in ('args','root_uuid','root_sha256','data_ramdisk_sha256','components','trust'):
        assert prior[k]==meta[k],k
    blob=cur['kernel.macho.adt']
    ram1=check_interrupts.nodes(old['kernel.macho.adt'],REF)
    ram2=check_interrupts.nodes(blob,REF)
    target=check_interrupts.nodes(ADT['build_adt'](ADT['DEFAULT_SPEC']),REF)
    profile.verify_nodes(REF,ram2)
    platform26.test_selection(REF,blob)
    assert ram2['']['compatible']==b'V53AP\0iPhone18,1\0AppleARM\0'+ram1['']['compatible']
    assert ram2['']['compatible'] in cur['kernel.macho'] and ram2['']['compatible'] not in old['kernel.macho']
    assert b'xiaomi,zorn' not in ram2['']['compatible']
    assert ram2['/buttons']==target['/buttons']
    assert ram2['/product']=={k:v for k,v in target['/product'].items() if k!='baseband-chipset'}
    l,r=flatten(ram1),flatten(ram2)
    per_boot={('/chosen','random-seed'),('/chosen','houji,pac-entropy')}
    diff={k for k in set(l)|set(r) if l.get(k)!=r.get(k)}
    allowed={('/','compatible'),('/product','model'),('/product','product-name'),('/chosen','osenvironment')}
    allowed|={('/chosen',n) for n in profile.STATUS}
    assert diff==allowed|per_boot, diff^allowed
    assert all(r[k]==target[k[0]][k[1]] for k in allowed if k[0]=='/chosen' and k in r)
    assert set(ram1)==set(ram2)
    for name in ['iphone-display.json','touch-gpio.json']:
        left=trial26.read(RAM1/'checks'/name);right=trial26.read(out/'checks'/name)
        for k in ('kernel_sha256','object'):left.pop(k,None);right.pop(k,None)
        assert left==right,(name,[k for k in left if left[k]!=right.get(k)])
    display=trial26.read(out/'checks/iphone-display.json')
    assert display['panel']==[1116,2480] and display['uniform_scale']==[1240,1311]
    assert display['panel_transform']=='height-fill-centred-horizontal-crop'
    assert (display['width'],display['height'],display['scale'])==(1206,2622,3)
    for path in ('/chosen','/','/product','/buttons'):
        assert all('xiaomi,zorn' not in str(v) for v in ram2[path if path!='/' else ''].values())
    orig=(LAB/'bound-root/kernel.macho.adt').read_bytes()
    props=trial26.verified_properties(REF,LAB,orig,network_identity=True,ui_identity=True,k80_identity=True)
    header=(LAB/'kernel/nx-headers/ZornRootWindow26.h').read_text()
    plain=gpu_prepare26.plain_tree(REF,blob,props)
    expect_rejection(tree26.verify,REF,plain,header)
    for path,key,bad in [('/','compatible',ram1['']['compatible']),('/','compatible',target['']['compatible']),
                         ('/','model',b'iPhone19,2\0'),('/','target-type',b'V63\0'),
                         ('/product','product-name',b'Nubia Z60 Ultra\0'),('/product','model',b'zte,nx721j\0'),
                         ('/chosen','zorn26,root-image-sha256',bytes(32)),('/arm-io/ufshc','reg',bytes(16)),
                         ('/chosen','amfi-only-platform-code',bytes(4)),('/buttons','home-button-type',bytes(4)),
                         *[('/chosen',n,None) for n in profile.STATUS]]:
        tree,_=ADT['parse_adt'](plain);fields=ADT['find_node'](tree,path)[0]
        fields[:]=[(name,v) for name,v in fields if name!=key]
        if bad is not None:fields.append((key,bad))
        mutated=encode(tree)
        expect_rejection(trial26.validate_tree,REF,mutated,orig,sha(mutated),props)
    result=dict(boot_sha256=meta['boot_sha256'],kernel_sha256=sha(cur['kernel.macho']),
                adt_sha256=sha(blob),baseline_sha256=prior['boot_sha256'],node_count=len(ram2),
                changes=sorted(p.rstrip('/')+'/'+key for p,key in allowed),hardware_nodes_unchanged=True,
                identity=meta['k80_identity'],new_trace_profile='RAM2',invalid_cases_refused=15,
                uefi_args_trustcache_root_seed_unchanged=True,display_touch_sources_unchanged=True,
                hardware_verified=False)
    print(json.dumps(result,indent=2))


if __name__=='__main__':main(Path(sys.argv[1]).resolve())
