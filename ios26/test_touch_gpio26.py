"""Run the actual bus code against simulated command DB, RSC and TLMM registers."""
import subprocess
import tempfile
from pathlib import Path

HERE=Path(__file__).resolve().parent


def main():
    with tempfile.TemporaryDirectory() as td:
        root=Path(td);(root/"IOKit").mkdir()
        (root/"IOKit/IOLib.h").write_text("#include <stdint.h>\n#include <stddef.h>\nusing vm_offset_t=uintptr_t; using vm_size_t=size_t;\ninline void IODelay(unsigned){}\ninline void IOSleep(unsigned){}\n")
        source=root/"test.cpp"
        source.write_text(r'''
#include <cassert>
#include <cstdint>
#include <cstring>
#include <cstdarg>
#define __builtin_arm_dsb(x) ((void)0)
#include "NX721JTouchBus26.inc"
alignas(4096) static uint32_t tlmm[0xb0000/4], db[0x20000/4], rsc[0x10000/4];
extern "C" uintptr_t ml_io_map(uintptr_t pa,size_t) {
    if(pa==0xf100000)return uintptr_t(tlmm);
    if(pa==0x81c60000)return uintptr_t(db);
    if(pa==0x17a20000)return uintptr_t(rsc);
    return 0;
}
namespace nx721j_touch_bus { void line(const char *,...){} }
static void put16(uint8_t*p,unsigned v){p[0]=v;p[1]=v>>8;}
static void prepare(unsigned major,bool complete=true) {
    memset(db,0,sizeof(db));memset(rsc,0,sizeof(rsc));
    auto*p=reinterpret_cast<uint8_t*>(db);db[1]=0x0c0330db;
    put16(p+8,4);put16(p+10,0);put16(p+14,1);
    memcpy(p+144,"ldob12",7);db[(144+16)/4]=0x40000;
    rsc[0]=major<<16;
    if(major!=2 && major!=3)return;
    auto r=major==3?nx721j_touch_bus::kRscV3:nx721j_touch_bus::kRscV2;
    rsc[(0xd00+r.status)/4]=1;
    rsc[0xd00/4]=0x80;
    if(complete)rsc[(0xd00+r.irq_stat)/4]=1;
    for(unsigned c=0;c<3;c++)rsc[(0xd00+c*r.cmd_stride+r.cmd_status)/4]=(1<<8)|(1<<16);
}
int main() {
    using namespace nx721j_touch_bus;
    assert(bus_init());
    assert((tlmm[(161*0x1000+4)/4]&2)==0);
    assert((tlmm[(28*0x1000+4)/4]&2)==0);
    assert(tlmm[(51*0x1000+4)/4]==2);
    for(unsigned major:{2u,3u}) {
        prepare(major);assert(iovdd_on());
        auto r=major==3?kRscV3:kRscV2;
        assert(rsc[(0xd00+r.data)/4]==1800);
        assert(rsc[(0xd00+r.cmd_stride+r.data)/4]==7);
        assert(rsc[(0xd00+2*r.cmd_stride+r.data)/4]==1);
        assert(rsc[(0xd00+r.cmd_enable)/4]==0);
        assert(rsc[(0xd00+r.irq_en)/4]==0x80);
    }
    prepare(1);assert(!iovdd_on());assert(rsc[0xd00/4]==0);
    prepare(3,false);assert(!iovdd_on());assert(rsc[0xd00/4]==0x80);
    prepare(3);db[1]=0;assert(!iovdd_on());assert(rsc[0xd00/4]==0x80);
    prepare(3);reinterpret_cast<uint8_t*>(db)[144+5]='4';assert(!iovdd_on());
    prepare(3);db[(144+16)/4]=0x30000;assert(!iovdd_on());
    chip_power(true);assert(tlmm[(28*0x1000+4)/4]==2);assert(tlmm[(161*0x1000+4)/4]==2);
    chip_power(false);assert(tlmm[(28*0x1000+4)/4]==0);assert(tlmm[(161*0x1000+4)/4]==0);
    uint8_t bytes[8]={0xf1};assert(!transfer(nullptr,bytes,8));assert(!transfer(bytes,nullptr,1033));
    assert(transfer(bytes,bytes,8));assert(tlmm[(51*0x1000+4)/4]==2);
}
'''.replace('#include <cstdarg>','#include <cstdarg>\n#include <initializer_list>'))
        exe=root/"check"
        subprocess.run(["xcrun","clang++","-std=c++17","-Wall","-Wextra","-Werror",
                        "-fsanitize=address,undefined","-I",str(root),"-I",str(HERE),str(source),"-o",str(exe)],check=True)
        subprocess.run([str(exe)],check=True)
    print("PASS actual GPIO SPI bus: correct 1.8V L12B vote, version checks, timeout, invalid DB/resource, IRQ restoration and reset pins")


if __name__=="__main__":main()
