"""Compile the exact generated NX read-only observer with fake kernel mapping primitives."""
import subprocess,tempfile,sys
from pathlib import Path
from check_graphics_trace26 import evaluate

KERNEL=r'''
#include <cassert>
#include <cstdint>
#include <cstring>
#include <cstdio>
using DTEntry=unsigned;
using IOByteCount=uint64_t;
using vm_offset_t=uint64_t;
static const unsigned PAGE_SIZE=16384,kSuccess=0,kernel_task=1;
enum {kIODirectionIn=1,kIODirectionInOut=2,kIOMemoryMapperNone=4,
 kIOMapAnywhere=8,kIOMapWriteCombineCache=16,kIOMapReadOnly=32,kIOMapCacheMask=16};
unsigned long gPhysBase=0x8c0000000ul,gPhysSize=8ul<<30;
static uint8_t record[44];
static constexpr uint64_t base=0xe4940000,bytes=12763136,va=0x880000000;
static int fault=0,descriptors=0,maps=0,visits=0,bad=-1,calls=0;
static int SecureDTLookupEntry(void*,const char *path,DTEntry *e){
 assert(!strcmp(path,"/chosen"));*e=1;return fault==1;
}
static int SecureDTGetProperty(DTEntry e,const char *s,const void **d,unsigned *size){
 assert(e==1 && !strcmp(s,"nx721j,scanout-reservation"));*d=record;*size=fault==2?32:44;return 0;
}
template<class T> struct OSSharedPtr{
 T *value;
 OSSharedPtr(T *p):value(p){}
 ~OSSharedPtr(){if(value)value->release();}
 explicit operator bool()const{return value;}
 T *operator->()const{return value;}
};
struct IOMemoryMap{
 unsigned getMapOptions(){return (fault==8?0:kIOMapReadOnly)|(fault==9?0:kIOMapWriteCombineCache);}
 uint64_t getPhysicalAddress(){return base+(fault==10);}
 uint64_t getVirtualAddress(){return va+(fault==11);}
 uint64_t getLength(){return bytes-(fault==12);}
 void release(){--maps;}
};
struct IOMemoryDescriptor{
 static IOMemoryDescriptor *withPhysicalAddress(uint64_t b,uint64_t n,unsigned d){
    ++calls;assert(b==base && n==bytes && d==(kIODirectionIn|kIOMemoryMapperNone));
    if(fault==3)return nullptr;
    static IOMemoryDescriptor obj;++descriptors;return &obj;
 }
 uint64_t getLength(){return bytes-(fault==4);}
 uint64_t getPhysicalSegment(unsigned off,IOByteCount *span,unsigned mode){
    assert(!off && mode==kIOMemoryMapperNone);*span=bytes-(fault==5);return base+(fault==6);
 }
 IOMemoryMap *createMappingInTask(unsigned task,unsigned off,unsigned options,unsigned start,uint64_t n){
    assert(task==kernel_task && !off && !start && n==bytes);
    assert(options==(kIOMapAnywhere|kIOMapWriteCombineCache|kIOMapReadOnly));
    if(fault==7)return nullptr;
    static IOMemoryMap m;++maps;return &m;
 }
 void release(){--descriptors;}
};
extern "C" uint64_t kvtophys(vm_offset_t addr){
 assert(addr>=va && addr<va+bytes);
 assert(addr-va==(visits==779?bytes-1:PAGE_SIZE*visits));
 return addr-va+base+(visits++==bad?PAGE_SIZE:0);
}
'''
VERIFY=r'''
int main(){
 namespace A=Nx22ScanoutAlias345;
 static_assert(NX22_SCANOUT_BYTES==bytes && NX22_SCANOUT_BACK==base && NX22_SCANOUT_WORDS==11);
 auto observe=[](){
    uint32_t result[A::Words]{},opt=0;visits=0;
    A::observe(result,nullptr,&opt);
    assert(!maps && !descriptors);
    if(result[A::Status]==Nx22ScanoutAliasVerified){
       assert(result[A::FirmwareStatus]==Nx22ScanoutReserved && result[A::VerifiedPages]==779 &&
              result[A::PageBytes]==PAGE_SIZE && result[A::PhysicalBase]==base &&
              result[A::Extent]==bytes && opt==kIOMapWriteCombineCache && visits==780);
       return true;
    }
    return false;
 };
 assert(!observe());
 for(unsigned i=1;i<Nx22ScanoutReserved;++i){
    nx22_scanout_record(record,Nx22ScanoutFirmwareStatus(i));assert(!observe());
 }
 nx22_scanout_record(record,Nx22ScanoutReserved);
 for(auto &byte:record){byte^=1;assert(!observe());byte^=1;}
 auto old=gPhysBase;gPhysBase=base;assert(!observe());gPhysBase=old;assert(!calls);
 IOMemoryMap *writer=nullptr;uint32_t words[A::Words]{};A::observe(words,&writer);
 assert(!calls && !writer);
 for(fault=1;fault<=12;++fault)assert(!observe());
 fault=0;assert(observe());
 for(bad=0;bad<780;++bad)assert(!observe() && visits==bad+1);
 bad=-1;assert(observe());
 puts("PASS generated read-only alias observer: 779 page offsets plus last byte, 12 lookup/descriptor/map faults, 44 corruptions, firmware rejection, no writer or leaked handle");
}
'''
def run(source):
    text=source.read_text()
    a=text.index('#ifndef NX22_SCANOUT_HANDOFF_345_H')
    end='} // namespace Nx22ScanoutAlias345'
    b=text.index(end,a)+len(end)
    snippet='\n'.join(l for l in text[a:b].splitlines() if not l.startswith('#include <') or l in ('#include <stddef.h>','#include <stdint.h>'))
    with tempfile.TemporaryDirectory() as temp:
        exe=Path(temp)/'check'
        subprocess.run(['xcrun','clang++','-x','c++','-std=c++17','-Wall','-Werror',
                        '-fsanitize=address,undefined','-fno-sanitize-recover=all','-o',exe,'-'],
                       check=True,input=(KERNEL+snippet+'\n'+VERIFY).encode())
        subprocess.run([exe],check=True)
    e=[dict(code='20D',result=8,a=(8<<32)|16384,b=(779<<32)|16),
       dict(code='20E',result=0,a=(0xe4940000<<32)|12763136,b=(0xe3940000<<32)|4464)]
    v=evaluate(e)
    assert all(v['observations'][k]=='observed' for k in ('back_alias_readonly','panel_buffers'))
    assert not v['dpu_direct_scanout_proven']
    e[0]['b']-=1<<32
    assert evaluate(e)['observations']['back_alias_readonly']=='check'
if __name__=='__main__':run(Path(sys.argv[1]))
