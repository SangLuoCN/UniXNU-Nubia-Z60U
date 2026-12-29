// Use R6 store logic as-is. Substitute RAM only for DMA, block I/O, timer and XNU scheduler.
#include <cassert>
#include <cstdio>
#include <cstdlib>
#include <string>
#include "NX721JTrace26.h"
static uint8_t nx6Id[16];
constexpr uint64_t kZornUnixnuFirst=107224832,kZornUnixnuLast=124002047,writableFirst=122691328;
namespace ZornRootWindow26 { constexpr uint64_t AbsoluteByteStart=464963764224ULL,Bytes=34359738368ULL; }
namespace ZornPlatformGpt26 { constexpr uint64_t LogLba=109516544; }
using IOReturn=int;
using wait_result_t=int;
using thread_t=void *;
constexpr int kIOReturnSuccess=0,KERN_SUCCESS=0,kDataOffset=0;
constexpr thread_t THREAD_NULL=nullptr;
static uint8_t disk[NxTrace::Count][4096],dma[4096];
static bool nx6Issued,gRecoveryArmed,gLogEnabled,gLogArmed,locked;
static unsigned nx6Slot, writes, reads, checks, fault;
static uint64_t rem=300000000;
static struct {bool ready; int lock; uint8_t *virt; int hc; bool poisoned;} gHost={true,1,dma,1,false};
extern "C" bool zorn26_platform_recovery_ready(){return rem>0 && fault!=8;}
extern "C" uint64_t zorn26_platform_trial_remaining_us(){return rem;}
extern "C" bool zorn26_platform_trial_admit(){return fault!=9;}
static bool preemption_enabled(){return true;}
static bool ml_at_interrupt_context(){return false;}
static bool ml_get_interrupts_enabled(){return true;}
static int native_ufs_store_mode(){return fault==10?0:2;}
static bool PE_parse_boot_argn(const char *,int *v,unsigned){*v=fault==11?301:300;return true;}
static bool validateRetainedGptLocked(){assert(locked);++checks;return fault!=1;}
static void IOLockLock(int){assert(!locked);locked=true;}
static void IOLockUnlock(int){assert(locked);locked=false;}
static bool hostClearUcd(){return true;}
static IOReturn read4kLocked(unsigned lun,uint32_t lba,unsigned n,uint8_t *dst){
    assert(locked && !lun && n==1 && lba==NxTrace::Base+nx6Slot && nx6Slot<NxTrace::Count);
    if(fault==2)return 1;
    memcpy(dst,disk[nx6Slot],4096);reads++;
    if(fault==4 && writes)dst[4095]^=1;
    return 0;
}
static IOReturn hostScsiDir(unsigned lun,const uint8_t *cdb,unsigned n,unsigned direction,
                            unsigned bytes,unsigned,uint32_t *status){
    assert(!lun && n==10 && direction==1 && bytes==4096 && nx6Slot==writes && locked);
    uint8_t packet[32]={1,32};packet[14]=16;memcpy(packet+16,cdb,10);
    assert(NxTrace::allow(packet,direction,bytes,nx6Issued,nx6Slot));
    assert(cdb[0]==0x2a && cdb[1]==8 && cdb[8]==1 && !cdb[6] && !cdb[7] && !cdb[9]);
    uint32_t lba=uint32_t(cdb[2])<<24|uint32_t(cdb[3])<<16|uint32_t(cdb[4])<<8|cdb[5];
    assert(lba==122167040+writes && lba<122167552 && writes<512);
    if(fault==3)return 1;
    memcpy(disk[writes++],dma,bytes);*status=fault==7?1:0;return 0;
}
static void thread_terminate(int){}
static int current_thread(){return 1;}
static void thread_deallocate(thread_t){}
static void IOSleep(unsigned ms){assert(!locked && rem>=ms*1000);rem-=ms*1000;}
extern "C" void nx6_emit(unsigned,int,uint64_t,uint64_t);
static int kernel_thread_start(void (*f)(void*,int),void*,thread_t *t){
    nx6_emit(0xc0,0,0,0);nx6_emit(0xd0,0,0,0);
    nx6_emit(0x110,0,(1ULL<<50)-1,50);
    for (int i=0;i<5961;i++)nx6_emit(0x124,0,1ULL<<(i%50),i*10000ULL);
    nx6_emit(0x118,0,5961,59610000);nx6_emit(0xe2,22,1,0);
    f(nullptr,0);*t=dma;return 0;
}
#include "NX721JTraceStore26.inc"
int main(int argc,char**argv){
    assert(argc==3 && strlen(argv[2])==32);
    for(unsigned i=0;i<16;i++)nx6Id[i]=uint8_t(strtoul(std::string(argv[2]+i*2,2).c_str(),nullptr,16));
    for(unsigned s=0;s<512;s++){
        uint8_t p[32]={1,32};p[14]=16;NxTrace::cdb(p+16,s);
        assert(NxTrace::allow(p,1,4096,true,s));
        assert(!NxTrace::allow(p,1,4096,false,s) && !NxTrace::allow(p,1,4096,true,s+1));
        assert(!NxTrace::allow(p,2,4096,true,s) && !NxTrace::allow(p,1,8192,true,s));
        for(unsigned bit=0;bit<256;bit++){
            p[bit/8]^=uint8_t(1u<<(bit%8));
            assert(!NxTrace::allow(p,1,4096,true,s));
            p[bit/8]^=uint8_t(1u<<(bit%8));
        }
    }
    fault=unsigned(atoi(argv[1]));
    if(fault==5)disk[0][400]=1;
    if(fault==6)disk[2][4]=1;
    if(fault==12)gHost.poisoned=true;
    nx6_start();
    assert(!locked && !nx6Issued);
    unsigned n=writes;
    nx6_start();assert(writes==n);
    if(!fault){
        assert(writes>=48 && writes<=512 && checks==writes && reads==2*writes && nxFirst==5967 && !nxDropped);
        assert(fwrite(disk,1,sizeof(disk),stdout)==sizeof(disk));
    }else if(fault==4 || fault==7)assert(writes==1 && nx6Slot==0);
    else if(fault==6)assert(writes==2 && disk[2][4]==1);
    else assert(!writes);
}
