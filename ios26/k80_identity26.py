"""Use the K80 23G90 Apple platform identity on the physical NX721J hardware tree."""
from pathlib import Path
import re
import runpy
import struct

import check_interrupts
import sources
import tree26
from firmware26 import require, revision, sha

HERE = Path(__file__).resolve().parent
APPLE = b'V53AP\0iPhone18,1\0AppleARM\0'
COMPATIBLE = APPLE + tree26.COMPATIBLE
HEADER = 'ZornRootWindow26.h'
SPEC = 'profiles/os/ios-26.6.2-23G90/k80-hw-adt-spec.json'
# K80's typed development-board declarations. No change to the physical
# fuses, AMFI policy, signed root, TrustCache, installed Data or activation services.
STATUS = {
    'certificate-production-status': 0,
    'effective-production-status-ap': 0,
    'certificate-security-mode': 1,
    'effective-security-mode-sep': 1,
}
REMOVED = {
    '/product': {'model': b'zte,nx721j\0', 'product-name': b'Nubia Z60 Ultra\0'},
    '/chosen': {'osenvironment': b'main\0'},
}


def reference(ref):
    require(revision(ref) == sources.K80, 'K80 revision changed')
    api = runpy.run_path(str(ref / 'scripts/build-zorn-ios26-adt.py'))
    nodes = check_interrupts.nodes(api['build_adt'](ref / SPEC), ref)
    require(nodes['']['compatible'] == APPLE + b'xiaomi,zorn\0qcom,sm8650\0'
            and nodes['']['model'] == b'iPhone18,1\0' and nodes['']['target-type'] == b'V53\0',
            'Unexpected K80 23G90 phone profile')
    for name, number in STATUS.items():
        require(nodes['/chosen'][name] == struct.pack('<I', number), 'K80 status changed: '+name)
    for path, fields in REMOVED.items():
        require(set(fields).isdisjoint(nodes[path]), 'K80 now declares a previously absent property')
    return nodes


def selected(props):
    return 'compatible' in props.get('/', {})


def extend(ref, props):
    nodes = reference(ref)
    require(not selected(props) and set(STATUS).isdisjoint(props['/chosen']), 'Conflicting identity')
    props['/']['compatible'] = COMPATIBLE
    props['/chosen'].update({name:nodes['/chosen'][name] for name in STATUS})


def validate_props(ref, props):
    require(props['/']['compatible'] == COMPATIBLE, 'Expected V53AP and exact NX721J hardware suffix')
    nodes = reference(ref)
    require(all(props['/chosen'].get(n) == nodes['/chosen'][n] for n in STATUS),
            'Incomplete 23G90 platform status')


def strip_original(path, fields):
    expected = {'compatible':tree26.COMPATIBLE} if path=='/' else REMOVED.get(path, {})
    require(all(dict(fields).get(k)==v for k,v in expected.items()), 'Unexpected original fields '+path)
    fields[:] = [(k,v) for k,v in fields if k not in expected]


def verify_nodes(ref, nodes):
    k = reference(ref)
    root = dict(k[''])
    del root['zorn,hardware-model']
    root.update({'compatible':COMPATIBLE, 'nx721j,hardware-model':b'Nubia Z60 Ultra NX721J\0'})
    product = dict(k['/product'])
    del product['baseband-chipset']
    require(nodes['']==root and nodes['/product']==product and nodes['/buttons']==k['/buttons'],
            'Apple product profile or physical device identity changed')
    ch = nodes['/chosen']
    require(all(ch.get(n)==k['/chosen'][n] for n in (*STATUS, 'display-scale', 'darwinboot-memory-size')),
            'Wrong K80 platform declarations')
    require('osenvironment' not in ch and ch.get('amfi-only-platform-code')==struct.pack('<I',1)
            and ch.get('crypto-hash-method')==b'sha2-384\0' and 'vmm-present' not in nodes['/defaults'],
            'Unexpected operating environment or platform policy')
    require(not any(p in nodes for p in ('/baseband','/product/audio','/arm-io/ft3683','/arm-io/wlan')),
            'Unexpected K80 hardware imported')


def restore_original(ref, current, old):
    # Normalize only after exact readback. The existing full-tree comparison
    # must still reject every unrelated byte change, including hardware nodes.
    verify_nodes(ref,current)
    require(old['']['compatible']==tree26.COMPATIBLE, 'Unrecognized board preimage')
    for path,expected in REMOVED.items():
        require(all(old[path].get(k)==v and k not in current[path] for k,v in expected.items()),
                'Wrong removed property: '+path)
        current[path].update(expected)


def consumer_header(ref, original):
    api=runpy.run_path(str(ref/'scripts/build-zorn-ios26-adt.py'))
    parse=api['parse_c_byte_array']
    require(parse(original,'NativeCompatible')==tree26.COMPATIBLE,'Unexpected bound root board')
    values=','.join(hex(x) for x in COMPATIBLE)
    changed,n=re.subn(r'NativeCompatible\[\] = \{[^}]+\};','NativeCompatible[] = {'+values+'};',original)
    require(n==1 and parse(changed,'NativeCompatible')==COMPATIBLE,'Board header replacement failed')
    for name in ('ImageSha256','WindowBytes'):
        require(parse(original,name)==parse(changed,name),'Changed signed root: '+name)
    return changed


def check_kernel(base, result, enabled):
    ref=base/'references/UniXNU-zorn'
    local=result/'gpu-start'/HEADER
    require(local.exists()==enabled, 'Kernel platform identity selection mismatch')
    if not enabled:
        return
    original=(base/'.local-build/nx26/kernel/nx-headers'/HEADER).read_text()
    require(local.read_text()==consumer_header(ref,original),'Root board consumer drift')
    source=(local.parent/'NX721JGpuRootPlatform26.cpp').read_text()
    require(source.count('property(*root,"compatible",NativeCompatible,sizeof(NativeCompatible))')==2,
            'Both root and GPU must check the full compatible list')
    require(COMPATIBLE in (result/'linked/kernel.macho').read_bytes(),'Missing compiled V53AP compatible')
    return dict(reference=sources.K80,spec_sha256=sha(ref/SPEC),generator_sha256=sha(Path(__file__)),
                consumer_sha256=sha(local),kernel_sha256=sha(result/'linked/kernel.macho'),
                compatible=COMPATIBLE.rstrip(b'\0').decode().split('\0'),chosen_u32=STATUS,
                removed={path:sorted(v) for path,v in REMOVED.items()},
                nx721j_hardware_suffix_preserved=True,system='iPhone18,1',target='V53',
                display=[1206,2622],panel=[1116,2480],uniform_scale=[1240,1311],
                root_and_gpu_exact_matching=True,hardware_validated=False)
