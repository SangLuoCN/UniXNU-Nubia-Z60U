"""Translate NX721J regulator links and validate their semantics against the K80 ARC input."""
from pathlib import Path
import re
import struct
from firmware26 import require, sha
from gpu_topology26 import LIVE_SHA, HANDLE_BASE, cells

REFERENCE='6a0e632471f5a127357312f723fa38e4e2f76a57cce720550d0a9f3d778df13f'
PREFIX='/soc/rsc@17a00000/drv@2/'
# Android regulator bindings spell upstream edges using regulator-name.
# Two names exceed the ADT property-name limit. Keep the same edge under
# the native vin-supply key and resolve the original Linux phandle first.
PARENTS={
    'pm_v6d_s3_mmcx_voter_level-parent-supply':'regulator-pm-v6d-s3-mmcx-voter-level',
    'pm_v6d_s3_gfx_voter_level-parent-supply':'regulator-pm-v6d-s3-gfx-voter-level',
    'pm_v8_s1_level-parent-supply':'regulator-pm-v8-s1-level',
}


def reference(path):
    require(sha(path)==REFERENCE, 'K80 ARC input schema changed')
    source=path.read_text()
    raw={}
    for i,j,values in re.findall(r'char data_(\d+)_(\d+)\[\]=\{([0-9,]+)\}',source):
        raw[i,j]=bytes(map(int,values.split(',')))
    rows={}
    for name,i,count in re.findall(r'\{"([^"]+)",properties_(\d+),(\d+)u\}',source):
        body=re.search(r'Property properties_'+i+r'\[\]=\{(.*?)\};',source,re.S)[1]
        entries=re.findall(r'\{"([^"]+)",data_(\d+)_(\d+),(\d+)u\}',body)
        require(len(entries)==int(count) and name.startswith(PREFIX),'Wrong ARC group')
        rows[name]={k:raw[a,b][:int(size)] for k,a,b,size in entries}
    require(len(rows)==18,'Expected 5 ARC groups and 13 voters')
    return rows


def canonical(path):
    return '/'.join(s.split('@')[0] for s in path.split('/'))


def header(ref,nodes,linux):
    from gpu_sources26 import table
    path=ref/'native/ios26/board/include/ZornGen7ArcNativeInputMetadata26.inc'
    expected=reference(path)
    known={row['phandle']:name for name,row in expected.items() if 'phandle' in row}
    selected={}
    edges=[]
    for name,want in expected.items():
        row=nodes[canonical(name)]
        require(row['nx721j,source-path']==name.encode()+b'\0' and
                row['nx721j,source-fdt-sha256']==bytes.fromhex(LIVE_SHA),'ARC origin mismatch')
        keys=set(row)-{'nx721j,source-path','k80,source-path','nx721j,source-fdt-sha256',
                       'nx721j,linux-phandle','k80,source-phandle'}
        require(keys==set(want),'Different ARC fields '+name+str(keys^set(want)))
        for key,value in want.items():
            if key.endswith('-supply'):
                parent=known[value]
                actual=nodes[canonical(parent)]['phandle']
                require(row[key]==actual and len(actual)==4,'Wrong supply parent '+name)
                origin=next((k for k in PARENTS if k in linux[name]),key)
                require(linux[name][origin]==linux[parent]['phandle'],'Wrong Linux regulator edge')
                edges.append([name,origin,parent])
            elif key=='phandle':
                handle,=cells(linux[name][key])
                require(row[key]==struct.pack('<I',HANDLE_BASE+handle),'ARC handle mismatch')
            else:
                require(row[key]==value,'Different ARC value '+name+' '+key)
        selected[name]=row
    require(len(edges)==7,'Incomplete ARC supply graph')
    # The reference digest indexes the K80 *semantic* vote table shared by
    # the other owners. Its admission above is independent of the actual NX
    # source digest checked in each native node and in the root worker.
    body,_=table('ZornGen7ArcNativeInput26',selected,list(expected),False)
    body+='constexpr size_t node_count=sizeof(nodes)/sizeof(nodes[0]);\n}\n'
    return body, edges


def generate(ref,out,nodes,linux):
    generated,edges=header(ref,nodes,linux)
    (out/'NX721JArcNativeInput26.inc').write_text(generated)
    s=(ref/'native/ios26/board/ZornGen7ArcNodes26.cpp').read_text()
    from capture26 import swap
    # Keep the original source digest and exact property comparison.
    s=swap(s,'#include "ZornGen7ArcNativeInputMetadata26.inc"',
        '''#define ZornGen7ArcNativeInput26 ZornReferenceArc26
#include "ZornGen7ArcNativeInputMetadata26.inc"
#undef ZornGen7ArcNativeInput26
#include "NX721JArcNativeInput26.inc"
namespace ZornGen7ArcNativeInput26 { using ZornReferenceArc26::source_digest; }''')
    (out/'NX721JGen7ArcNodes26.cpp').write_text(s)
    return edges


def cx_sources(ref, out, nodes):
    """Retain the exact two-node CX check including location, parent and SMMU clock edges."""
    from gpu_sources26 import table
    from capture26 import swap
    root=ref/'native/ios26/board'
    paths=['/soc/syscon@3d99168','/soc/qcom,gdsc@3d99108']
    selected={}
    for path in paths:
        row=nodes[canonical(path)].copy()
        require(row['nx721j,source-path']==path.encode()+b'\0' and
                row['nx721j,source-fdt-sha256']==bytes.fromhex(LIVE_SHA),'CX source')
        loc=path.split('@')[-1].encode()
        require(row['AAPL,unit-string']==loc,'Wrong CX location')
        # XNU consumes the unit bytes into the NUL-terminated location.
        row['AAPL,unit-string']=loc+b'\0'
        selected[path]=row
    syscon,cx=selected.values()
    regulator=nodes[canonical(PREFIX+'rpmh-regulator-cxlvl/regulator-pm-v8-s8-level')]
    smmu=nodes['/arm-io/gpu-smmu']
    gcc=nodes['/gcc']['phandle']
    gpucc=nodes['/arm-io/gpucc']['phandle']
    require(syscon['reg']==struct.pack('<QQ',0x3d99168,4) and
            cx['reg']==struct.pack('<QQ',0x3d99108,4) and
            cx['hw-ctrl-addr']==syscon['phandle'] and
            cx['parent-supply']==regulator['phandle'] and
            cx['regulator-name']==b'gpu_cc_cx_gdsc\0' and
            cx['clocks']==gcc+struct.pack('<I',34),'Invalid CX regulator graph')
    require(smmu['vdd-supply']==cx['phandle']==nodes['/arm-io/gmu']['vddcx-supply'] and
            smmu['qcom,regulator-names']==b'vdd\0' and
            smmu['clocks']==b''.join(p+struct.pack('<I',n) for p,n in
                [(gpucc,18),(gcc,37),(gcc,38),(gpucc,0)]) and
            smmu['clock-names']==b'gpu_cc_hlos1_vote_gpu_smmu\0gcc_gpu_memnoc_gfx\0gcc_gpu_snoc_dvm_gfx\0gpu_cc_ahb\0',
            'Invalid CX/SMMU clock graph')
    handle,=struct.unpack('<I',cx['phandle'])
    parent,=struct.unpack('<I',regulator['phandle'])
    body,_=table('ZornGen7CxNativeInput26',selected,paths,False)
    body+='constexpr const char *gmu_path="/arm-io/gmu@2D68000";\n'
    body+=f'constexpr uint32_t cx_phandle={handle}u,parent_phandle={parent}u;\n'+'}\n'
    (out/'NX721JCxNativeInput26.inc').write_text(body)
    power=(root/'include/ZornGen7SmmuPowerSource26.inc').read_text()
    (out/'NX721JSmmuPowerSource26.inc').write_text(swap(power,'native_cx=17u',f'native_cx={handle}u'))
    for unit,old,new in [('Gen7CxGdscNodes26','ZornGen7CxNativeInput26','NX721JCxNativeInput26'),
                         ('Gen7DarwinBoardOwner','ZornGen7SmmuPowerSource26','NX721JSmmuPowerSource26')]:
        src=(root/('Zorn'+unit+'.cpp')).read_text()
        (out/('NX721J'+unit+'.cpp')).write_text(swap(src,f'#include "{old}.inc"',f'#include "{new}.inc"'))
    source=(root/'ZornGen7StartupOwner26.cpp').read_text()
    observer=(Path(__file__).parent/'NX721JDomains11.inc').read_text()
    hook='void ZornGen7StartupOwner26::worker(void *context,wait_result_t)'
    source=swap(source,hook,observer+'\n'+hook)
    source=swap(source,'    owner.runOnce();','    owner.runOnce();\n    if(s.commandDbCapturedResources)nx11Domains(&s.result);')
    (out/'NX721JGen7StartupOwner26.cpp').write_text(source)
    return dict(cx=handle,parent=parent,clock_indices=[18,37,38,0])
