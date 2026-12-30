"""RAM8/RAM9 compiled-header comparison. Only counts and the last SCTLR were measured.
All addresses, bank assignments, failure injections and unreported values are synthetic.
"""
import json,sys,tempfile,subprocess as sp
from pathlib import Path
from live_cdc26 import KERNEL,REF
sm=KERNEL/'xnu-src/iokit/Kernel/houji-ufs-root'
board=REF/'native/ios26/board'
ram8,ram9,case=map(lambda a:Path(a).resolve(),sys.argv[1:])
trace=json.loads((case/'analysis/summary.json').read_text())
assert trace['revision']=='RAM8' and trace['trial_id']==json.loads((ram8/'checks/ram-trace.json').read_text())['trial_id']
usb={i['code']:i for i in trace['usb_cdc']['events']}
assert usb['1AC']['ctl']==64 and usb['1AE']['aux_three']==64 and usb['1A6']['phase']==15
sample=int(usb['1AD']['idle_ctl'],16)
assert sample and not sample&1
port=(REF/'soc/sm8650/Test/ft3683-apps-smmu-lease.cpp').read_text()
port=port[port.index('struct Port {'):port.index('struct Memory {')].replace('0x1222','0x5111')
port=port.replace('    unsigned writes = 0;', '    unsigned mode=0, writes=0, ctrlWrites=0;')
port=port.replace('                p.reg(at) = (at == bank(66)', '''                assert(at!=bank(67)+4);
                if(at==bank(67)){
                    ++p.ctrlWrites;
                    if (p.mode==3 && !v)return 0; // disable ignored
                    if (p.mode==4 && v)v^=4;      // wrong AFE
                    if (p.mode==5 && v)v&=~0x1000u; // documented ASIDPNE readback
                }
                if(p.mode==6 && at==bank(67)+0x38)v^=1;
                if(p.mode==7 && at==0x804)return 0; // SMR publication lost
                p.reg(at) = (at == bank(66)''')
test=r'''
#include <memory>
#include <cassert>
#include <cstdio>
#include "NX721JUsbDomain6.h"
namespace Smmu=NxUsb6;
''' + port + r'''
int main(){
 using namespace Smmu;
 auto p=std::make_unique<Port>();
 p->reg(0)=0x2b0406;
 p->reg(Port::bank(5))=0;p->reg(Port::bank(5)+0x24)=0;
 for(unsigned j:{6u,7u,8u,9u})p->reg(0x800+4*j)=0x33;
 for(unsigned j:{65u,66u,68u,69u})p->reg(Port::bank(j)+0x58)=2;
 for(unsigned j=1;j<70;++j)if(j!=3 && !p->reg(Port::bank(j)+0x58)){
     p->reg(Port::bank(j)+4)=3;
     p->reg(Port::bank(j))=SAMPLE;
 }
 Plan plan{};Census counts{};
 auto rc=select(p->io(),70,plan,counts);
 assert(!p->writes && counts.clean==100 && counts.occupied==3 && counts.observedAux==64 && counts.fsr==4);
 printf("RAM%d: simulated uniform disabled control %08x, rejected=%u eligible=%u status=%u\n",
        REV,SAMPLE,counts.ctl,counts.eligible,rc);
#if REV==8
 assert(rc==ArmSmmu4KCapacity && counts.ctl==64 && counts.eligible==0);
#else
 assert(rc==0 && counts.ctl==0 && counts.eligible==64 && plan.domains[0].bank==67);
 // Sweep varied images. Selecting a disabled bank must never imply writes.
 uint32_t seed=0x735d77;
 for(unsigned i=0;i<4096;++i){
    seed=seed*1664525u+1013904223u;
    p->reg(Port::bank(67))=seed&~1u;
    assert(select(p->io(),70,plan,counts)==0 && counts.eligible==64 && plan.domains[0].bank==67);
    p->reg(Port::bank(67))=seed|1u;
    assert(select(p->io(),70,plan,counts)==0 && plan.domains[0].bank!=67);
    assert(!p->writes);
 }
 p->reg(Port::bank(67))=SAMPLE;
 alignas(16384) static uint8_t data[DataSize],tables[16384];
 for(unsigned mode=0;mode<13;++mode) {
    auto q=std::make_unique<Port>(*p);
    q->mode=mode;
    auto cb=Port::bank(67);
    auto &ctl=q->reg(cb);
    if(mode==8)q->reg(0xc04)=0;
    if(mode==9){
        q->reg(cb)=0xffffffff;
        assert(select(q->io(),70,plan,counts)!=ArmSmmu4KSuccess && !q->writes);
        continue;
    }
    if(mode==10){
        q->reg(0x1000+4*67)=0x20000;
        assert(select(q->io(),70,plan,counts)==0 && plan.domains[0].bank!=67 && !q->writes);
        continue;
    }
    if(mode==11){
        q->reg(cb+0x20)=0x4000;
        assert(select(q->io(),70,plan,counts)==0 && plan.domains[0].bank!=67 && !q->writes);
        continue;
    }
    unsigned quietCount=0;
    auto quiet=[&](){
        ++quietCount;
        if(mode==2 && quietCount==2)ctl^=0x800;
        if(mode==12 && quietCount==3)ctl|=1;
        return true;
    };
    auto publish=[&](const void *ptr,size_t){if(ptr==tables && mode==1)ctl|=1;};
    DomainOwner owner;owner.io=q->io();
    rc=owner.attach(70,{data,0x500004000},{tables,0x500100000},quiet,publish);
    assert(q->reg(0xc00+4*104)==70 && q->reg(0x800+4*104)==0x80000060);
    assert(q->reg(cb+4)==3);
    if(mode==0 || mode==5 || mode==8) {
        assert(!rc && owner.phase==9 && owner.healthy() && !owner.offRead);
        assert(owner.expectedCtl==0x1027 && owner.activeCtl==(mode==5?0x27u:0x1027u));
        assert(owner.streamPhase==4 && owner.tables.leaf_pages==3);
        ctl^=4;assert(!owner.healthy());ctl^=4;assert(!owner.healthy());
    } else {
        assert(rc && !owner.active && !owner.healthy());
        if(mode==1 || mode==2 || mode==12)assert(!q->writes);
        if(mode==3)assert(q->ctrlWrites==1 && !q->reg(cb+0x20) && owner.offRead==SAMPLE);
        if(mode==4)assert(owner.changedFields&1);
        if(mode==6)assert(owner.changedFields&128);
        if(mode==7)assert(owner.phase==8 && q->reg(0xc04)==Fault);
    }
 }
 puts("PASS 4096 paired M=0/M=1 cases + 13 full or refusal paths; ownership changes, ignored disable, invalid state, TLB, ASIDPNE, AFE, MAIR, SMR, runtime latch");
#endif
}
'''
with tempfile.TemporaryDirectory() as tmp:
 d=Path(tmp)
 (d/'host.cpp').write_text(test)
 flags=['-O1','-fsanitize=address,undefined','-fno-sanitize-recover=all','-iquote',sm,'-iquote',KERNEL/'nx-board-include']
 objs=[]
 for name in ('','Context','Program','Streams','Audit'):
    file=(board if name=='Program' else sm)/('ArmSmmu4K'+name+'.c')
    obj=d/(file.stem+'.o')
    sp.run(['xcrun','clang',*flags,'-c',file,'-o',obj],check=True)
    objs.append(obj)
 for rev,folder in enumerate((ram8,ram9),8):
    inc=folder/'source/emitted'
    sp.run(['xcrun','clang++','-std=c++17',*flags,'-iquote',inc,f'-DREV={rev}',f'-DSAMPLE={sample}u',d/'host.cpp',*objs,'-o',d/'test'],check=True)
    sp.run([d/'test'],check=True)
