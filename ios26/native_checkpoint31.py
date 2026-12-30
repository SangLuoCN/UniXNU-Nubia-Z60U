"""Separate CPU cache policy from guarded DPU scan and retain the first risky steps."""
from capture26 import swap

def display(text):
 text=swap(text,'static TUNABLE(uint32_t, gZornFbCoh, "zorn_fb_coh", 1);',
  'static TUNABLE(uint32_t, gZornFbCoh, "zorn_fb_coh", 1);\nstatic constexpr bool nxCpuCoh31=false;')
 text=swap(text,'    if (gZornFbCoh && __atomic_load_n(&zorn_direct_io_coherent, __ATOMIC_ACQUIRE) == 2u &&',
  '    if (nxCpuCoh31 && __atomic_load_n(&zorn_direct_io_coherent, __ATOMIC_ACQUIRE) == 2u &&')
 text=swap(text,'#include "ZornDpuSmmu26.h"','extern "C" bool nx31Checkpoint(unsigned,uint64_t,uint64_t);\n#include "ZornDpuSmmu26.h"')
 anchor='extern "C" unsigned nx30ReadScanGate(uint32_t *out){return nxScanGate30.read(out);}'
 text=swap(text,anchor,anchor+'''
static bool nx31Present(MiniIOSurface *surface,const int32_t *src,const int32_t *dst,
    unsigned width,unsigned height,bool coherent,unsigned swap,unsigned producer,unsigned tail,unsigned done){
    static unsigned attempts;static bool started;
    const unsigned attempt=++attempts;
    const bool checkpoint=!started || attempt<=8u;
    if(checkpoint && !nx31Checkpoint(0x240,(uint64_t(swap)<<32)|producer,(uint64_t(tail)<<32)|done))return false;
    started=true;
    const bool result=ZornDpuSmmu26::tryPresent(surface,src,dst,width,height,coherent);
    if(checkpoint)nx6_emit(0x241,result?0:1,(uint64_t(swap)<<32)|surface->sid,
        (uint64_t(__atomic_load_n(&zorn_dpu_smmu_state,__ATOMIC_ACQUIRE))<<32)|
          __atomic_load_n(zorn_dpu_zc_stats+4,__ATOMIC_RELAXED));
    return result;
}''')
 text=swap(text,'scanned = ZornDpuSmmu26::tryPresent(surfaces[0], zcSrc, zcDst, fWidth, fHeight, gpuCoh);',
  'scanned = nx31Present(surfaces[0], zcSrc, zcDst, fWidth, fHeight, gpuCoh,swapWord(swap,SWAP_ID),producerFence,actualTail,actualDone);')
 return text

def smmu(text):
 text=swap(text,'    nxDpuRecord29.publish(nxDpuValues29);',
  '    nxDpuRecord29.publish(nxDpuValues29);\n    nx6_emit(0x245,0,(uint64_t(nxDpuValues29[0])<<32)|field,value);')
 text=swap(text,'    const uintptr_t smmu = smmuMap->getVirtualAddress();', '''    if(!nx31Checkpoint(0x242,kDpuSlot,kDpuBank)){
        OSSafeReleaseNULL(smmuMap);OSSafeReleaseNULL(mdpMap);
        __atomic_store_n(&zorn_dpu_smmu_state,0xdead0018u,__ATOMIC_RELEASE);return;
    }
    const uintptr_t smmu = smmuMap->getVirtualAddress();''')
 anchor='    // Keep the root and its mappings from the first register change.'
 text=swap(text,anchor,'''    if(!nx31Checkpoint(0x243,kDpuExpectedSmr,kDpuBank)){
        OSSafeReleaseNULL(tables);IOFreeData(scratch,sizeof(SlotScratch));
        OSSafeReleaseNULL(smmuMap);OSSafeReleaseNULL(mdpMap);
        __atomic_store_n(&zorn_dpu_smmu_state,0xdead0019u,__ATOMIC_RELEASE);return;
    }
'''+anchor)
 return text

def store(d,text):
 text=swap(text,'static unsigned nxFirst, nxPrevious;','static unsigned nxFirst, nxPrevious;\nstatic unsigned nx31Ack;')
 text=swap(text,'    nxFirst+=nxFrame.count;','    nxFirst+=nxFrame.count;\n    __atomic_store_n(&nx31Ack,nxFirst,__ATOMIC_RELEASE);')
 a=text.index('extern "C" void nx6_emit(unsigned code,int error,uint64_t a,uint64_t b) {')
 b=text.index('\n}\n',a)+3
 body=text[a:b]
 body=body.replace('extern "C" void nx6_emit','static unsigned nx31Enqueue')
 body=body.replace('return;','return 0;')
 body=swap(body,'    __atomic_store_n(&x.ready,1u,__ATOMIC_RELEASE);','    __atomic_store_n(&x.ready,1u,__ATOMIC_RELEASE);\n    return pos+1;')
 text=text[:a]+body+'''
extern "C" void nx6_emit(unsigned code,int error,uint64_t a,uint64_t b){
    (void)nx31Enqueue(code,error,a,b);
}
extern "C" bool nx31Checkpoint(unsigned code,uint64_t a,uint64_t b){
    if(code<0x240 || code>0x243 || !preemption_enabled() || ml_at_interrupt_context() ||
       !ml_get_interrupts_enabled() || !__atomic_load_n(&nxStarted,__ATOMIC_ACQUIRE) ||
       __atomic_load_n(&nxStopped,__ATOMIC_ACQUIRE))return false;
    const unsigned ticket=nx31Enqueue(code,0,a,b);
    if(!ticket)return false;
    uint64_t begin=0,now=0;absolutetime_to_nanoseconds(mach_absolute_time(),&begin);
    do{
        if(__atomic_load_n(&nx31Ack,__ATOMIC_ACQUIRE)>=ticket)return true;
        if(__atomic_load_n(&nxStopped,__ATOMIC_ACQUIRE))return false;
        IOSleep(1);
        absolutetime_to_nanoseconds(mach_absolute_time(),&now);
    }while(now>=begin && now-begin<500000000ULL);
    nx6_emit(0x244,-1,(uint64_t(code)<<32)|ticket,__atomic_load_n(&nx31Ack,__ATOMIC_ACQUIRE));
    return false;
}
'''+text[b:]
 p=d/'NX721JMilestones26.h'
 p.write_text(swap(p.read_text(),'    return code == 0x180','    return (code>=0x240 && code<=0x244) || code == 0x180'))
 return text
