"""Build the exact APPs SMMU primitives linked on NX721J and replay K80 register fixtures."""
import subprocess as sp,tempfile,json
from pathlib import Path
import usb_route7 as route
from live_cdc26 import KERNEL,REF
sm=KERNEL/'xnu-src/iokit/Kernel/houji-ufs-root'
board=REF/'native/ios26/board'
probe=(REF/'soc/sm8650/Test/ft3683-apps-smmu-lease.cpp').read_text()
probe=probe[probe.index('struct Port {'):probe.index('struct Memory {')]
probe=probe.replace('0x1222','0x5111').replace('at == 0x808 || ','').replace(' || at == 0xc08','').replace('at == 0x1000 + 66 * 4 || ','').replace('at == 0x1800 + 66 * 4 || ','').replace('at >= bank(66)','at >= bank(67)')
regs=json.loads((REF/'docs/evidence/k80-ios26-usb-cdc-ref-observed-2026-11-13.json').read_text())['decoded']['registers']
values=','.join(str(regs[f])+'u' for f in ('power','clocks','core','hardware','gctl','dctl','dsts','id0','id1','id2','scr0','route','cbar','sctlr','cba2r'))
test=r'''
#include <cassert>
#include <cstdio>
#include <memory>
#include "NX721JUsbDomain6.h"
namespace Smmu=NxUsb6;
''' + probe + r'''
#include "ZornUsbCdcProbe26.h"
namespace Check=ZornUsbCdcProbe26;
constexpr uint32_t k80[]={K80_VALUES};
struct BootRegisters {
    Port &app;
    uint32_t map(uint32_t p,unsigned){return p;}
    uint32_t read(uint32_t base,unsigned offset){
        if(base==0x139000)return k80[offset==4?0:1];
        if(base==0x0a600000){
            switch(offset){case 0xc120:return k80[2];case 0xc140:return k80[3];case 0xc110:return k80[4];
              case 0xc704:return k80[5];case 0xc70c:return k80[6];default:assert(false);}
        }
        assert(base==0x15000000);return app.reg(offset);
    }
};
static void check_probe(Port &p) {
    p.reg(0x20)=k80[7];p.reg(0x24)=k80[8];p.reg(0x28)=k80[9];p.reg(0)=k80[10];
    p.reg(0x808)=0x80000040;p.reg(0xc08)=k80[11];
    p.reg(0x1010)=k80[12];p.reg(Port::bank(4))=k80[13];p.reg(0x1810)=k80[14];
    BootRegisters io{p};Check::Snapshot snapshot{};
    assert(Check::inspect(io,snapshot)==Check::Result::IdentityRoute && snapshot.matches==1);
    p.reg(0x808)=0;p.reg(0xc08)=0;
    snapshot={};
    assert(Check::inspect(io,snapshot)==Check::Result::MissingStream && snapshot.matches==0);
    puts("PASS K80 observed register fixture + exact USB matching slot, then RAM5 missing stream condition");
}
int main(){
 using namespace Smmu;
 alignas(16384) static uint8_t data[DataSize],tables[16384];
 for (int test=0;test<29;++test) {
    auto p=std::make_unique<Port>();DomainOwner owner;owner.io=p->io();
    Page mem{data,0x500004000},page{tables,0x500100000};
    if(!test)check_probe(*p);
    if(test>=13) p->reg(0)=0x2b0406; // actual RAM6 control
    if (test>=13 && test<=16) {
       for(unsigned i=1;i<107;++i)if(i!=3 && i!=104)p->reg(0xc00+4*i)=0x20300;
       if(test==14)p->reg(0xc04)=0x10000;
       if(test==15)for(unsigned i=1;i<107;++i)if(i!=3 && i!=104)p->reg(0x800+4*i)=0x40;
       if(test==16)for(unsigned i=1;i<107;++i)if(i!=3 && i!=104)p->reg(0x800+4*i)=0x33;
    }
    if(test==17 || test==18) {
       for(unsigned i=1;i<71;++i)if(i!=3 && i!=5 && i!=70)p->reg(Port::bank(i))=test==17?0x1026:1;
    }
    if(test==20)for(unsigned i=1;i<71;++i)p->reg(Port::bank(i)+4)=0x103;
    if(test==21) {
       for(unsigned i=1;i<107;++i)if(i!=3 && i!=104)p->reg(0xc00+4*i)=0xffffffff;
       for(unsigned i=1;i<71;++i)p->reg(Port::bank(i)+4)=0x103;
    }
    // RAM7 logged totals, not individual bank identities. Synthetic indices.
    if (test>=22) {
        p->reg(Port::bank(5))=0;p->reg(Port::bank(5)+0x24)=0;
        for(unsigned j:{6u,7u,8u,9u})p->reg(0x800+4*j)=0x33;
        for(unsigned j:{65u,66u,68u,69u})p->reg(Port::bank(j)+0x58)=2;
        for(unsigned i=1;i<70;++i)if(i!=3)
            p->reg(Port::bank(i)+4)=(test==23 && i!=67)?0x103:3;
        if(test==26) p->reg(Port::bank(67)+4)=0;
        if(test==27) for(unsigned i=1;i<70;++i)p->reg(Port::bank(i)+4)=0x103;
        if(test==28) for(unsigned i=1;i<70;++i)p->reg(Port::bank(i)+0x20)=0x1000;
    }
    switch(test) {
    case 1: p->reg(0x808)=0x80000040;break;
    case 2: p->reg(0x808)=0x800f0041;break;
    case 3: p->reg(0x48)=1;break;
    case 4: p->reg(0)&=~0x400;break;
    case 5: page.physical=mem.physical+0x4000;break;
    case 6: p->reg(0x28)=0x5222;break;
    case 7: p->failAt=Port::bank(67)+0x20;break;
    case 8: p->reg(Port::bank(67)+0x7f4)=1;break;
    case 9: mem.physical=1ull<<36;break;
    case 10: p->failAt=0x804;break;
    }
    unsigned calls=0;
    auto quiet=[&](){
       ++calls;
       if(test==25 && calls==2)p->reg(Port::bank(67)+4)=0;
       return calls!=2 || test!=11;
    };
    auto publish=[&](const void *ptr,size_t n){
       assert(n==16384);
       if (ptr==tables && test==24)p->reg(Port::bank(67)+4)=0;
       if (ptr==tables && test==19)p->reg(0x804)=0x80000040;
       if (ptr==tables && test==12) tables[16]^=1;
    };
    auto rc=owner.attach(70,mem,page,quiet,publish);
    assert(p->reg(0xc00+4*104)==70 && p->reg(0x800+4*104)==0x80000060);
    if(test==16)assert(owner.phase==14);
    if(test==18 || test==20)assert(owner.phase==15);
    if(test==21)assert(owner.phase==16);
    if(test==22) {
       auto &a=owner.stats;
       assert(a.valid==2 && a.invalid==105 && a.unknown==5 && a.clean==100);
       assert(a.occupied==3 && a.fsr==4 && a.observedAux==64 && a.eligible==64);
    }
    if(test==23)assert(owner.stats.eligible==1 && owner.stats.otherAux==63);
    if(test==24 || test==25)assert(rc==ArmSmmu4KStateMismatch && !p->writes);
    if(test==27 || test==28)assert(owner.phase==15 && !p->writes);
    if(!test || test==13 || test==14 || test==15 || test==17 || test==22 || test==23 || test==26){
       if(rc)fprintf(stderr,"phase=%u status=%u\n",owner.phase,rc);
       assert(!rc && owner.healthy() && p->reg(0x804)==0x80000040 && p->reg(0xc04)==67);
       assert(owner.tables.leaf_pages==3 && owner.ranges[1].permissions==ArmSmmu4KRead);
       assert(p->reg(Port::bank(67))==0x1027);
       if (test>=22){
           assert(owner.auxRead==(test==26?0u:3u));
           assert(p->reg(Port::bank(67)+4)==owner.auxRead);
           assert(owner.programPhase==5 && !owner.programFault);
           p->reg(Port::bank(67)+4)=0x103;assert(!owner.healthy());
       }
       p->reg(Port::bank(67)+0x58)=2;assert(!owner.healthy());
       p->reg(Port::bank(67)+0x58)=0;assert(!owner.healthy());
    }else{
       assert(rc && !owner.healthy());
       if(test!=7 && test!=8 && test!=10)assert(!p->writes);
    }
    assert(owner.attach(70,mem,page,quiet,publish)==ArmSmmu4KBusy);
 }
 puts("PASS 29 scenes: RAM7 totals, single 3 among 63 unknown, zero preference, ACTLR change at scan/commit/runtime, residual tables; RAM6 geometry, SMR VALID, SHCFG, inactive context, separate 14/15/16, double-scan race");
 puts("PASS exact SID, UFS/ASID exclusion, fault latch, read-only TX, only 3 mapped pages, conflicts, timeouts, corrupt tables, no replay");
}
'''
with tempfile.TemporaryDirectory() as tmp:
 d=Path(tmp)
 (d/'NX721JUsbSelect6.h').write_text(route.selector())
 (d/'host.cpp').write_text(test.replace('K80_VALUES',values))
 args=['-O1','-g','-fsanitize=address,undefined','-fno-sanitize-recover=all','-iquote',d,'-iquote',route.HERE,'-iquote',sm,'-iquote',KERNEL/'nx-board-include']
 objs=[]
 for name in ('','Context','Program','Streams','Audit'):
    file=(board if name=='Program' else sm)/('ArmSmmu4K'+name+'.c')
    obj=d/(file.stem+'.o')
    sp.run(['xcrun','clang',*args,'-c',file,'-o',obj],check=True)
    objs.append(obj)
 sp.run(['xcrun','clang++','-std=c++17',*args,d/'host.cpp',*objs,'-o',d/'test'],check=True)
 sp.run([d/'test'],check=True)
