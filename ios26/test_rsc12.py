"""Compile XNU's ARM64 address decoder and replay the actual two ADTs."""
import json,os,struct,subprocess,tempfile,sys
from pathlib import Path
import gpu_sources26 as src
import p0_26
from test_k80_identity26 import BASE,REF,LAB,read_image,check_interrupts


def check(original,new):
    def row(blob):
        t=check_interrupts.nodes(blob,REF)
        soc=t['/soc']
        ac,sc=[int.from_bytes(soc.get(k,b''),'little') for k in ('#address-cells','#size-cells')]
        data=t['/soc/rsc']['reg']
        assert len(data)==48
        return ac,sc,data
    a,b=row(original),row(new)
    assert a[:2]==(0,0) and b[:2]==(2,2) and a[2]==b[2]
    code=(LAB/'kernel/xnu-src/iokit/Kernel/IODeviceTreeSupport.cpp').read_text()
    funcs=code[code.index('static IOPhysicalAddress\nCellsValue('):code.index('// Given addr & len cells')]
    body=code[code.index('cells = sizeCells + addressCells;',code.index('IODTResolveAddressing( IORegistryEntry')):]
    body=body[:body.index('array = OSArray')]
    test='''
#include <cstdio>
#include <cstdint>
#include <cassert>
using UInt32=uint32_t;using IOPhysicalAddress=uint64_t;
static uint64_t IOPhysical32(UInt32 hi,UInt32 lo){return uint64_t(hi)<<32|lo;}
struct IORegistryEntry{unsigned ac,sc;};
constexpr int gIODTSizeCellKey=1,gIODTAddressCellKey=2;
bool GetUInt32(IORegistryEntry *e,int k,UInt32 *v){
    *v=(k==1)?e->sc:e->ac;
    return *v!=0;
}
''' +funcs+'''
struct Property {
    UInt32 data[12]={DATA};
    unsigned getLength(){return sizeof(data);}
    void *getBytesNoCopy(){return data;}
};
void run(unsigned ac,unsigned sc,unsigned expected){
    IORegistryEntry soc{ac,sc};Property source;auto *addressProperty=&source;
    UInt32 sizeCells,addressCells,cells,*reg;
    int num;
    IODTGetCellCounts(&soc,&sizeCells,&addressCells);
    '''+body+'''
    assert(num==expected);
    printf("cells=%u+%u ranges=%d",addressCells,sizeCells,num);
    for(unsigned i=0;i<expected;i++,reg+=cells){
        const auto phys=CellsValue(addressCells,reg), len=CellsValue(sizeCells,reg+addressCells);
        printf(" %llx/%llx",(unsigned long long)phys,(unsigned long long)len);
        if(expected==3)assert(phys==0x17a00000ull+i*0x10000 && len==65536);
    }
    printf("\\n");
}
int main(){run(0,0,4);run(2,2,3);}
'''
    with tempfile.TemporaryDirectory() as d:
        cpp=Path(d)/'r.cpp'
        cpp.write_text(test.replace('DATA',','.join(map(str,struct.unpack('<12I',a[2])))))
        subprocess.run(['xcrun','clang++','-std=c++17','-fsanitize=address,undefined','-fno-sanitize-recover=all',
                        cpp,'-o',cpp.with_suffix('')],check=True)
        subprocess.run([cpp.with_suffix('')],check=True)


if __name__=='__main__':
    os.environ['PATH']=str(BASE/'.local-build/mtools-4.0.49')+os.pathsep+os.environ['PATH']
    original=read_image(BASE/'RAM11-测试包')[0]['kernel.macho.adt']
    if len(sys.argv)>1:new=read_image(Path(sys.argv[1]))[0]['kernel.macho.adt']
    else:
        with p0_26.build_profile('RAM12'):
            new=src.topology.project(BASE,LAB/'gpu-live-20261230/live.dtb',(LAB/'bound-root/kernel.macho.adt').read_bytes())[0]
    check(original,new)
