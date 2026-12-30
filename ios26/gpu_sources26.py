"""Generate exact NX721J ICC/SMMU consumer tables from the measured projection.

No register programming, firmware identity change or success stub is emitted.
The consumers retain their byte/length/child-count comparisons.
"""
import argparse
import hashlib
import json
import re
import runpy
import struct
from pathlib import Path
import gpu_topology26 as topology
from firmware26 import require,sha


def array(name,data):
    return 'constexpr uint8_t '+name+'[]={'+','.join(str(x) for x in (data or b'\0'))+'};\n'


def flatten(api,raw):
    tree,end=api['parse_adt'](raw);require(end==len(raw),'Invalid ADT')
    def visit(node,path='/'):
        values={path:dict(node[0])}
        for child in node[1]:
            name=dict(child[0])['name'].rstrip(b'\0').decode()
            values.update(visit(child,path.rstrip('/')+'/'+name))
        return values
    return visit(tree)


def table(namespace,nodes,paths,with_children):
    text='// SPDX-License-Identifier: GPL-2.0-only\n// Generated from the pinned NX721J live tree; preserve exact comparisons.\n'
    text+='namespace '+namespace+' {\nstruct Property {const char *key;const uint8_t *bytes;size_t count;};\n'
    text+='struct Node {const char *path;const Property *properties;size_t count'+(',children' if with_children else '')+';};\n'
    records=[];total=0
    for i,path in enumerate(paths):
        props=nodes[path];entries=[]
        for j,(key,value) in enumerate(props.items()):
            name=f'data_{i}_{j}';text+=array(name,value)
            entries.append('{'+json.dumps(key)+','+name+','+str(len(value))+'}')
        text+=f'constexpr Property properties_{i}[]={{'+','.join(entries)+'};\n'
        count=sum(p!='/' and topology.parent(p)==path for p in nodes)
        record='{'+json.dumps(path.lstrip('/') if with_children else path)+f',properties_{i},{len(props)}'+(','+str(count) if with_children else '')+'}'
        records.append(record);total+=len(props)
    text+='constexpr Node nodes[]={'+','.join(records)+'};\n'
    return text,total


def smmu_header(reference,nodes):
    source=(reference/'native/ios26/board/include/ZornGen7SmmuFwspecSource26.inc').read_text()
    # Keep the existing node order and selected properties; regenerate their
    # expected bytes rather than weakening the consumer's comparisons.
    rows=re.findall(r'\{"([^"\n]+)",properties_(\d+),(\d+)u?\}',source)
    require(len(rows)==6,'SMMU source schema drift')
    selected={};paths=[]
    for path,index,count in rows:
        require(path in nodes,'Missing SMMU source '+path)
        body=re.search(r'constexpr Property properties_'+index+r'\[\]=\{(.*?)\};',source,re.S).group(1)
        keys=re.findall(r'\{"([^"\n]+)"',body);require(len(keys)==int(count),'SMMU schema count drift')
        selected[path]={key:nodes[path][key] for key in keys};paths.append(path)
    text,_=table('ZornGen7SmmuFwspecSource26',selected,paths,False)
    tail=source[source.index('constexpr size_t ordinary_indices'):]
    return text+tail


def icc_header(nodes,source):
    prefix='/gpu-bus-source'
    paths=['/gem-noc','/mc-virt',prefix]+sorted(p for p in nodes if p.startswith(prefix+'/'))
    # The runtime indexes the first three explicitly. Everything after them
    # remains identified by path rather than a copied speed-bin index.
    selected={}
    keys0=('name','compatible','k80,source-path','k80,source-phandle','k80,source-icc-cells',
           'k80,source-voters','k80,source-voter-names','reg','k80,source-reg-be','k80,source-clocks','k80,source-clock-names')
    keys1=keys0[:7]
    for path in paths:
        keys=keys0 if path=='/gem-noc' else keys1 if path=='/mc-virt' else tuple(nodes[path])
        selected[path]={key:nodes[path][key] for key in keys}
    text,count=table('ZornGen7IccSource26',selected,paths,True)
    initial=[];peaks=[];ddr=topology.cells(nodes[prefix]['qcom,bus-table-ddr'])
    require('qcom,bus-table-ddr8' not in nodes[prefix],'DDR8-specific table needs an explicit runtime adapter')
    for path in paths:
        props=nodes[path]
        if 'qcom,initial-pwrlevel' not in props:continue
        index,=topology.cells(props['qcom,initial-pwrlevel'])
        rows=[p for p in paths if topology.parent(p)==path and 'reg' in nodes[p] and topology.cells(nodes[p]['reg'])==[index]]
        require(len(rows)==1,'Missing/ambiguous initial GPU power row')
        row=rows[0];bus,=topology.cells(nodes[row]['qcom,bus-min'])
        require(bus<len(ddr),'Initial bandwidth index outside table')
        peaks.append(ddr[bus]);initial.append('{'+json.dumps(path.lstrip('/'))+','+json.dumps(row.lstrip('/'))+','+str(index)+'}')
    require(initial and len(set(peaks))==1,'Bin-specific bootstrap bandwidth needs a runtime adapter')
    gem=struct.unpack('<QQ',nodes['/gem-noc']['reg']);require(gem[0]==0x24100000 and gem[1]>0,'Unexpected GEM resource')
    ddr_type,=topology.cells(source['/memory']['ddr_device_type']);require(ddr_type==8,'Unreviewed DDR type')
    text+=f'constexpr size_t property_capacity={count}+32;\n'
    text+='struct Initial {const char *bin;const char *row;uint32_t index;};\n'
    text+='constexpr Initial initial[]={'+','.join(initial)+'};\n'
    text+=f'constexpr uint32_t ddr_type={ddr_type},source_bootstrap_peak={peaks[0]}u;\n'
    text+=f'constexpr uint64_t gem_physical=0x{gem[0]:x},gem_bytes=0x{gem[1]:x};\n}}\n'
    return text


def clock_header(reference,nodes):
    original=(reference/'native/ios26/board/include/ZornGen7NativeClockInputMetadata26.inc').read_text()
    rows=re.findall(r'\{"([^"\n]+)",(-?\d+),properties_(\d+)(?:\+1)?,(\d+)u?,absent_\d+(?:\+1)?,(\d+)u?\}',original)
    require(len(rows)==19,'Native clock input schema drift')
    text='// SPDX-License-Identifier: GPL-2.0-only\nnamespace ZornGen7NativeClockInput26 {\n'
    text+='struct Property {const char *key;const uint8_t *bytes;size_t count;};\n'
    text+='struct Node {const char *path;int32_t parent;const Property *properties;size_t count;const char *const *absent;size_t absent_count;};\n'
    records=[]
    for i,(path,parent,index,nprops,nabsent) in enumerate(rows):
        # The K80 path is the measured native MakeReferenceTable path. Removing
        # unit components is used only to locate our projection record here.
        canonical='/'.join(part.split('@')[0] for part in path.split('/')) or '/'
        require(canonical in nodes,'Missing clock dependency '+canonical)
        props=nodes[canonical]
        body=re.search(r'constexpr Property properties_'+index+r'\[\]=\{(.*?)\};',original,re.S).group(1)
        keys=re.findall(r'\{"([^"\n]+)"',body)
        absent_body=re.search(r'constexpr const char \*absent_'+index+r'\[\]=\{(.*?)\};',original,re.S).group(1)
        scope=keys+re.findall(r'"([^"\n]+)"',absent_body)
        present=[];absent=[]
        for key in dict.fromkeys(scope):
            if key not in props:absent.append(key);continue
            value=props[key];name=f'nx_clock_{i}_{len(present)}';text+=array(name,value)
            present.append('{'+json.dumps(key)+','+name+','+str(len(value))+'}')
        text+=f'constexpr Property properties_{i}[]={{'+','.join(['{nullptr,nullptr,0}']+present)+'};\n'
        text+=f'constexpr const char *absent_{i}[]={{'+','.join(['nullptr']+[json.dumps(k) for k in absent])+'};\n'
        records.append('{'+json.dumps(path)+','+parent+f',properties_{i}+1,{len(present)},absent_{i}+1,{len(absent)}'+'}')
    text+='constexpr Node nodes[]={'+','.join(records)+'};\nconstexpr size_t node_count=sizeof(nodes)/sizeof(nodes[0]);\n}\n'
    return text


def generate(base,out):
    live=base/'.local-build/nx26/gpu-live-20261230/live.dtb';baseline=(base/'.local-build/nx26/bound-root/kernel.macho.adt').read_bytes()
    raw,report=topology.project(base,live,baseline);source=topology.parse_fdt(live.read_bytes())
    ref=base/'references/UniXNU-zorn';api=runpy.run_path(str(ref/'scripts/build-zorn-ios26-adt.py'));nodes=flatten(api,raw)
    out.mkdir(parents=True,exist_ok=False);(out/'gpu-topology.adt').write_bytes(raw)
    (out/'NX721JIccSource26.inc').write_text(icc_header(nodes,source))
    (out/'NX721JSmmuFwspecSource26.inc').write_text(smmu_header(ref,nodes))
    (out/'NX721JNativeClockInputMetadata26.inc').write_text(clock_header(ref,nodes))
    import p0_26
    if p0_26.arguments():
        import gpu_arc26
        report['arc_supply_edges']=gpu_arc26.generate(ref,out,nodes,source)
        report['cx_supply']=gpu_arc26.cx_sources(ref,out,nodes)
    gcc,=topology.cells(source[topology.SOURCES['/gcc']]['phandle'])
    voter='/soc/rsc@17a00000/drv@2/bcm_voter';voter_handle=source[voter]['phandle']
    for name in ('ZornGen7IccInputs26','ZornGen7IccVoter26','ZornGen7SmmuDomain26','ZornGen7ClockNodes26'):
        text=(ref/'native/ios26/board'/f'{name}.cpp').read_text()
        if name=='ZornGen7IccInputs26':
            require(text.count('be32(cells)!=0x2cu')==1,'ICC clock schema drift')
            text=text.replace('be32(cells)!=0x2cu',f'be32(cells)!=0x{gcc:x}u')
            text=text.replace('#include "ZornGen7IccSource26.inc"','#include "NX721JIccSource26.inc"')
        elif name=='ZornGen7IccVoter26':
            old='constexpr uint8_t sourcePhandle[]={0,0,0,0x25};';require(text.count(old)==1,'ICC voter schema drift')
            text=text.replace(old,'constexpr uint8_t sourcePhandle[]={'+','.join(map(str,voter_handle))+'};')
        elif name=='ZornGen7ClockNodes26':
            old='#include "ZornGen7NativeClockInputMetadata26.inc"';require(text.count(old)==1,'Clock input schema drift')
            text=text.replace(old,'#include "NX721JNativeClockInputMetadata26.inc"')
        else:
            old='#include "ZornGen7SmmuFwspecSource26.inc"';require(text.count(old)==1,'SMMU schema drift')
            text=text.replace(old,'#include "NX721JSmmuFwspecSource26.inc"')
        (out/f'NX721J{name[4:]}.cpp').write_text(text)
    report.update(consumer_source_tables_rebuilt=['ICC power/clock/provider projection','SMMU firmware specs','native clock input records'],
        linux_gcc_handle=gcc,linux_hlos_bcm_handle=struct.unpack('>I',voter_handle)[0],
        remaining_consumers_not_qualified=['DDR/core/hub metadata','SMMU power source','startup owner'])
    if p0_26.arguments():
        report['consumer_source_tables_rebuilt'] += ['ARC native groups and voters','CX, SMMU power graph']
        report['remaining_consumers_not_qualified'].remove('SMMU power source')
    else:
        report['remaining_consumers_not_qualified'].append('clock/regulator source inventories')
    (out/'gpu-sources.json').write_text(json.dumps(report,indent=2)+'\n')
    return report


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--workspace',type=Path,default=Path(__file__).resolve().parents[3]);p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();r=generate(a.workspace.resolve(),a.output.resolve())
    print(json.dumps({k:r[k] for k in ['adt_sha256','native_nodes','references','linux_gcc_handle','linux_hlos_bcm_handle','consumer_source_tables_rebuilt','remaining_consumers_not_qualified']},indent=2))
if __name__=='__main__':main()
