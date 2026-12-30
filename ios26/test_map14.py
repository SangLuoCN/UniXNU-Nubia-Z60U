"""Replay NX721J GPU reg-names against K80's actual CX guard. No hardware access."""
import os,sys,subprocess,tempfile,struct
from pathlib import Path
from test_k80_identity26 import BASE,REF,LAB,read_image,check_interrupts
import gpu_topology26 as topology
from gpu_mapping26 import project_apertures


def run(package):
    os.environ['PATH']=str(BASE/'.local-build/mtools-4.0.49')+os.pathsep+os.environ['PATH']
    def dt(p):return check_interrupts.nodes(read_image(p)[0]['kernel.macho.adt'],REF)
    old=dt(BASE/'RAM13-测试包')
    new=dt(package)
    gpu='/arm-io/gpu'
    assert new[gpu]['reg']==old[gpu]['reg']
    code=(REF/'native/ios26/board/ZornGen7RegisterMaps26.cpp').read_text()
    start=code.index('    constexpr char expectedNames[]=')
    guard=code[start:code.index('    s.cxResourceProperty=',start)]
    cxx=r'''
#include <cassert>
#include <cstdint>
#include <cstring>
#include <cstdio>
struct OSData {
    const void* p;
    size_t n;
    size_t getLength(){return n;}
    const void *getBytesNoCopy(){return p;}
    OSData *copyProperty(const char *key){assert(!strcmp(key,"reg-names"));return this;}
};
#define OSDynamicCast(cls,p) static_cast<cls *>(p)
bool accepted(void *address,size_t count){
    OSData property{address,count};
    struct {OSData *cxNames; OSData *providers[1];} s{nullptr,{&property}};
'''+guard+r'''
    return true;
}
int main(){
    uint8_t old[]={BEFORE},current[]={AFTER};
    assert(!accepted(old,sizeof(old)));
    assert(accepted(current,sizeof(current)));
    assert(!accepted(current,sizeof(current)-1));
    for(auto &v:current){v^=1;assert(!accepted(current,sizeof(current)));v^=1;}
    puts("PASS K80 prepareCxMiscMapping name check: RAM13 rejected, current accepted, truncated/changed inputs rejected");
}
'''
    for label,data in [('BEFORE',old),('AFTER',new)]:
        cxx=cxx.replace(label,','.join(map(str,data[gpu]['reg-names'])))
    with tempfile.TemporaryDirectory() as t:
        f=Path(t)/'map.cpp'
        f.write_text(cxx)
        subprocess.run(['xcrun','clang++','-std=c++17','-fsanitize=address,undefined','-fno-sanitize-recover=all',f,'-o',f.with_suffix('')],check=True)
        subprocess.run([f.with_suffix('')],check=True)
    raw=topology.parse_fdt((LAB/'gpu-live-20261230/live.dtb').read_bytes())
    for name in ('gpu','gmu'):
        path='/arm-io/'+name
        r=raw[topology.SOURCES[path]]
        cells=topology.cells(r['reg'])
        registers=b''.join(struct.pack('<QQ',a-topology.ARM_BASE,n) for a,n in zip(cells[::2],cells[1::2]))
        props={'reg-names':r['reg-names'],'reg':registers}
        assert project_apertures(name,props,new[path],topology.ARM_BASE)==new[path]['reg-names']
        for bad in ({'reg':registers[:-1]},{'reg':bytes(len(registers))},{'reg-names':r['reg-names'][:-1]},
                    {'reg-names':r['reg-names']+r['reg-names']}):
            try:project_apertures(name,props|bad,new[path],topology.ARM_BASE)
            except ValueError:continue
            raise AssertionError('Accepted malformed window list')
    print('PASS exact ranges and IDs projected from the pinned FDT; no added aperture')
if __name__=='__main__':run(Path(sys.argv[1]))
