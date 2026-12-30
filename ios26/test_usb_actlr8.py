"""Offline A/B comparison of the compiled-in RAM7 / RAM8 selection headers.
Only aggregate counts are known. Bank numbers and individual states are synthetic.
"""
import sys,tempfile,subprocess as sp
from pathlib import Path
from live_cdc26 import KERNEL,REF
sm=KERNEL/'xnu-src/iokit/Kernel/houji-ufs-root'
probe=(REF/'soc/sm8650/Test/ft3683-apps-smmu-lease.cpp').read_text()
probe=probe[probe.index('struct Port {'):probe.index('struct Memory {')].replace('0x1222','0x5111')
source=r'''
#include <memory>
#include <cassert>
#include <cstdio>
#include "NX721JUsbSelect6.h"
namespace Smmu=NxUsb6;
''' + probe + r'''
int main(){
 for (unsigned i=0;i<3;++i) {
    auto p=std::make_unique<Port>();
    p->reg(0)=0x2b0406;p->reg(Port::bank(5))=0;p->reg(Port::bank(5)+0x24)=0;
    for(unsigned j:{6u,7u,8u,9u})p->reg(0x800+4*j)=0x33;
    for(unsigned j:{65u,66u,68u,69u})p->reg(Port::bank(j)+0x58)=2;
    for(unsigned j=1;j<70;++j)if(j!=3)
       p->reg(Port::bank(j)+4)=i==0 || (i==1 && j==1)?3:0x103;
    Smmu::Plan plan{};Smmu::Census s{};
    auto rc=Smmu::select(p->io(),70,plan,s);
    assert(p->writes==0 && s.valid==2 && s.invalid==105 && s.unknown==5 && s.clean==100);
    assert(s.occupied==3 && s.fsr==4 && s.eligible+s.actlr==64);
    unsigned want=REV==7?0:i==0?64:i==1?1:0;
    assert(s.eligible==want && rc==(want?ArmSmmu4KSuccess:ArmSmmu4KCapacity));
    if(REV==7 && i!=2) assert(s.idleActlr==3);
    printf("RAM%d  synthetic_ACTLR3_count=%u  eligible=%u  status=%u  writes=%u\n",REV,i==0?64:i==1?1:0,s.eligible,rc,p->writes);
 }
}
'''
with tempfile.TemporaryDirectory() as tmp:
 d=Path(tmp);(d/'ab.cpp').write_text(source)
 for rev,folder in enumerate(sys.argv[1:],7):
    inc=Path(folder).resolve()/'source/emitted'
    sp.run(['xcrun','clang++','-std=c++17','-fsanitize=address,undefined','-fno-sanitize-recover=all',
            '-iquote',inc,'-iquote',sm,'-iquote',KERNEL/'nx-board-include',f'-DREV={rev}',d/'ab.cpp','-o',d/'ab'],check=True)
    sp.run([d/'ab'],check=True)
