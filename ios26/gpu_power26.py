"""Build NX721J Gen7.9.1 HFI input from the pinned Recovery FDT. No inferred SKU."""
import re
from pathlib import Path
import gpu_topology26 as dt
from firmware26 import require, sha
from capture26 import swap

HERE=Path(__file__).resolve().parent


def words(row,name,n=None):
    data=dt.cells(row[name])
    require(data and (n is None or len(data)==n),'Invalid '+name)
    return data


def inventory(nodes):
    require(words(nodes[dt.GPU],'qcom,chipid',1)==[0x43051401],'Wrong GPU')
    smem=words(nodes['/reserved-memory/smem_region@81d00000'],'reg',4)
    require(smem==[0,0x81d00000,0,0x200000],'Different SMEM aperture')
    ids=words(nodes['/'],'qcom,msm-id',4)[::2]
    require(ids==[0x22d,0x241],'Unknown SoC family')
    masks={}
    banks=[]
    for i in range(3):
        addr=0xc228000+4096*i
        r=nodes[f'/soc/tsens{i}@{addr:x}']
        require(words(r,'reg',4)[:2]==[addr,511],'Different TSENS region')
        banks.append(words(r,'phandle',1)[0])
        masks[banks[-1]]=0
    for path,node in nodes.items():
        if not re.fullmatch(r'(?:cpu-[0-9-]+|cpuss-\d+|gpuss-\d+)',path.split('/')[-1]):continue
        bank,sensor=words(node,'thermal-sensors',2)
        require(bank in masks and 0<sensor<16 and ('gpuss-' in path)==(bank==banks[2]) and
                not masks[bank]&(1<<sensor),'TSENS route mismatch')
        masks[bank]|=1<<sensor
    require(list(masks.values())==[0x7ffe,0x3e,0x1fe],'Unqualified temperature channels')
    require(words(nodes['/soc/qcom,cpufreq-hw'],'reg',8)==
            [x for i in range(4) for x in (0x17d91000+i*4096,4096)],'Unexpected EPSS layout')
    gpu=nodes[dt.GPU]
    ddr=words(gpu,'qcom,bus-table-ddr',10)
    cnoc=words(gpu,'qcom,bus-table-cnoc',2)
    gmu=words(nodes[dt.GMU],'qcom,gmu-freq-table',4)
    require(ddr[0]==0 and all(a<b for a,b in zip(ddr,ddr[1:])) and cnoc==[0,100] and
            gmu==[260000000,64,625000000,128],'Bad bandwidth or GMU input')
    root=dt.GPU+'/qcom,gpu-pwrlevel-bins'
    paths=dt.children(nodes,root)
    require(paths==[root+'/qcom,gpu-pwrlevels-'+str(i) for i in range(2)],'GPU bin set changed')
    bins=[]
    for i,path in enumerate(paths):
        meta=nodes[path]
        skus=words(meta,'qcom,sku-codes')
        require(skus==([3,0x100f1,0x200f1,0x100f2] if not i else [0]) and
                not any('speed-bin' in k for k in meta),'GPU SKU or speed filter changed')
        init,=words(meta,'qcom,initial-pwrlevel',1)
        rows={}
        for sub in dt.children(nodes,path):
            n=nodes[sub]
            index,=words(n,'reg',1)
            require(index not in rows and 'qcom,cx-level' not in n,'Ambiguous power level')
            freq,voltage,acd,bus,lo,hi=[words(n,'qcom,'+key,1)[0] for key in
                ('gpu-freq','level','acd-level','bus-freq','bus-min','bus-max')]
            require(0<lo<=bus<=hi<len(ddr) and freq and voltage and acd,'Bad OPP row')
            rows[index]=[freq,0,voltage,acd,bus,lo,hi]
        require(sorted(rows)==list(range((12,5)[i])) and init==len(rows)-1,'Bad initial row')
        ordered=[rows[j] for j in range(len(rows))]
        require(all(a[0]>b[0] for a,b in zip(ordered,ordered[1:])),'OPP order')
        bins.append(dict(suffix=i,sku=skus,initial=init,rows=ordered))
    return dict(soc=ids,ddr=ddr,cnoc=cnoc,gmu=gmu,bins=bins,tsens=list(masks.values()))


def render(data):
    def values(row):return ','.join(hex(v)+'u' for v in row)
    source=['// Generated from the pinned NX721J tree. No K80 power rows.']
    defaults=[]
    for b in data['bins']:
        i=b['suffix']
        source.append(f'constexpr Gen791SelectedPowerRow nxPower{i}[]={{')
        for j,v in enumerate(b['rows']):
            source.append('{%du,{%s},Gen791AcdLevel|Gen791BusMin|Gen791BusMax},'%(j,values(v)))
        source.append('};')
        import p0_26, gpu_cp26
        level=gpu_cp26.row_for(b) if p0_26.cp() else b['initial']
        row=b['rows'][level]
        defaults.append([len(b['rows']),level,row[0],row[4],data['ddr'][row[4]],data['ddr'][-1]])
    source.append('constexpr StockPowerAlternative nxAlternatives[]={{0,nxPower0,12},{1,nxPower1,5}};')
    for key in ['ddr','cnoc']:
        source.append('constexpr uint32_t nx%s[]={%s};'%(key,values(data[key])))
    source.append('constexpr StockVoteData stock_vote_data[]={{')
    source.append('{'+values(bytes.fromhex(dt.LIVE_SHA))+'},nxAlternatives,2,')
    source.append('{nxddr,sizeof(nxddr),10},{nxcnoc,sizeof(nxcnoc),2},')
    source.append('{{%s},{%s}}}};'%(values(data['gmu'][:2]),values(data['gmu'][2:])))
    policy='''#pragma once
#include <stdint.h>
namespace NxPower12 {
constexpr uint32_t SmemBase=0x81d00000, SmemBytes=0x200000;
constexpr uint8_t Digest[]={%s};
constexpr bool validSoc(uint32_t v){return %s;}
constexpr unsigned bin(uint32_t code){return (%s)?0:1;}
struct Entry {unsigned count,initial,hz,bus,ddr,maxDdr;};
constexpr Entry profile[]={{%s},{%s}};
}
'''%(values(bytes.fromhex(dt.LIVE_SHA)),' || '.join('v=='+hex(v) for v in data['soc']),
     ' || '.join('code=='+hex(v) for v in data['bins'][0]['sku']),values(defaults[0]),values(defaults[1]))
    return '\n'.join(source)+'\n',policy


def generate(base,out):
    board=base/'references/UniXNU-zorn/native/ios26/board'
    live=base/'.local-build/nx26/gpu-live-20261230/live.dtb'
    require(sha(live)==dt.LIVE_SHA,'Unreviewed power source')
    data=inventory(dt.parse_fdt(live.read_bytes()))
    votes,policy=render(data)
    (out/'NX721JVotes12.inc').write_text(votes)
    (out/'NX721JPowerData12.h').write_text(policy)
    src=(board/'ZornGen7HostVoteData26.cpp').read_text()
    (out/'NX721JGen7HostVoteData26.cpp').write_text(swap(src,'#include "ZornGen791StockVoteData.inc"',
                                                          '#include "NX721JVotes12.inc"'))
    path=out/'NX721JGen7DarwinBoardOwner.cpp'
    s=swap(path.read_text(),'#include "ZornNominalOpp305.h"',
        '#include "NX721JPowerData12.h"\nextern "C" bool nx12PowerBin(unsigned *);')
    begin=s.index('                    // The bound AB Power SKU')
    end=s.index('                    const auto prepared=board.prepareOwnedHostTables(selection);',begin)
    require('selection{sourceDigest,3,board}' in s[begin:end],'K80 static SKU selection changed')
    s=s[:begin]+'''                    unsigned bin=0;
                    if(!nx12PowerBin(&bin) || bin>=2){receiver.stopAndMask();return 45;}
                    const auto &opp=NxPower12::profile[bin];
                    const ZornGen7HostTableSelection26 selection{NxPower12::Digest,bin,board};
'''+s[end:]
    begin=s.index('                    // K80 stock SKU bin 3')
    end=s.index('                    const uint32_t clockVote[]',begin)
    s=s[:begin]+'''                    // Use the NX SKU's actual initial row, with HFI's reversed level order.
                    const uint32_t perfIndex=opp.count-opp.initial;
                    constexpr uint32_t invalidClock=0xffu,invalidAB=0xffff00ffu;
                    const uint32_t initialBus=opp.bus;
'''+s[end:]
    s=swap(s,'constexpr uint32_t firstDdr=ZornNominalOpp305::kDdrKbps,lastDdr=ZornNominalOpp305::kMaxDdrKbps;',
           'const uint32_t firstDdr=opp.ddr,lastDdr=opp.maxDdr;')
    path.write_text(s)
    tables=(board/'ZornGen7HostTables26.cpp').read_text()
    tables=swap(tables,'cfg.initLevel = (nLevels >= 6u) ? 6u : 1u;', 'cfg.initLevel = 1u;')
    tables=swap(tables,'cfg.initBus = 5u;', 'cfg.initBus = cfg.busFreq[cfg.initLevel];')
    import p0_26
    if p0_26.cp():
        tables=swap(tables,'cfg.initLevel = 1u;', '''if(s.suffix>=2u || nLevels!=NxPower12::profile[s.suffix].count)return kIOReturnBadArgument;
        cfg.initLevel = nLevels-NxPower12::profile[s.suffix].initial;''')
        tables='#include "NX721JPowerData12.h"\n'+tables
    (out/'NX721JGen7HostTables26.cpp').write_text(tables)
    return data
