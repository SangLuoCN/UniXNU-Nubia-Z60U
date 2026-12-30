// SPDX-License-Identifier: BSD-2-Clause-Patent
// Included in the signed-root trace unit. No calls back to GPU setup or to the
// retained writer from the USB event loop except for ordinary diagnostic events.
#include "NX721JLive5.h"
static NxLive5::Stream nxLive;
static void nxUsbPush(unsigned code,int error,uint64_t a,uint64_t b) {
    nxLive.push({nxTime(),code,error,a,b});
}
#if defined(NX5_HOST_TEST)
static void nxUsbStart() {}
#else
#include "ZornUsbCdcProbe26.h"
extern "C" vm_offset_t ml_io_map(vm_offset_t,vm_size_t);
extern "C" unsigned zorn26_cdc_stream201(vm_offset_t,unsigned (*)(void *,char *,unsigned,unsigned),void *);
extern "C" void zorn26_cdc_status(unsigned *,unsigned *,unsigned *,unsigned *,uint32_t *,uint32_t *);
#include "NX721JUsbAttach6.inc"
static uint64_t nxUsbStartUs;
static unsigned nxUsbNext(void *,char *out,unsigned cap,unsigned frame) {
    uint64_t now=nxTime();
    return nxLive.next(out,cap,frame,now,nx6Id,__atomic_load_n(&nxDropped,__ATOMIC_RELAXED),
                       now-nxUsbStartUs>=1790000000ULL);
}
extern "C" void nx5_cdc_tick(unsigned state,unsigned events,unsigned setups) {
    // Called on the sole USB worker, outside the endpoint critical section.
    static unsigned previous=~0u;
    static uint64_t nextSample;
    if (state!=previous) {
        previous=state;
        nx6_emit(0x1a4,0,state,(uint64_t(events)<<32)|setups);
    }
    if (__atomic_load_n(&nxStopped,__ATOMIC_ACQUIRE) && nxTime()>=nextSample) {
        nxRamSample();
        nextSample=nxTime()+5000000ULL;
    }
}
static void nxUsbWorker(void *,wait_result_t) {
    struct Maps {
        vm_offset_t dwc=0;
        vm_offset_t map(vm_offset_t address,vm_size_t size) {
            vm_offset_t p=ml_io_map(address,size);
            if(address==0x0a600000)dwc=nxDwcBase=p;
            if(address==0x15000000 && size==NxUsb6::ApertureBytes)nxAppsBase=p;
            return p;
        }
        uint32_t read(vm_offset_t base,unsigned off){return ml_io_read32(base+off);}
    } maps;
    ZornUsbCdcProbe26::Snapshot snapshot{};
    unsigned legacy=0;
    if (preemption_enabled() && !ml_at_interrupt_context() && ml_get_interrupts_enabled() &&
        !PE_parse_boot_argn("zorn26_gpu_cdc",&legacy,sizeof(legacy)) && nxRamSelected()) {
        const auto result=ZornUsbCdcProbe26::inspect(maps,snapshot);
        nx6_emit(0x1a2,result==ZornUsbCdcProbe26::Result::IdentityRoute?0:1,
                 unsigned(result),snapshot.matches);
        nx6_emit(0x1a5,0,(uint64_t(snapshot.id0)<<32)|snapshot.id1,
                 (uint64_t(snapshot.id2)<<32)|snapshot.scr0);
        nxUsbMissing=result==ZornUsbCdcProbe26::Result::MissingStream && snapshot.matches==0;
        if((result==ZornUsbCdcProbe26::Result::IdentityRoute || nxUsbMissing) && maps.dwc && nxAppsBase) {
            nxUsbStartUs=nxTime();
            const unsigned rc=zorn26_cdc_stream201(maps.dwc,nxUsbNext,nullptr);
            uint32_t phy[5]{},clocks[13]{};
            unsigned ev=0,setup=0,done=0,state=0;
            zorn26_cdc_status(&ev,&setup,&done,&state,phy,clocks);
            nx6_emit(0x1a3,int(rc),nxTime()-nxUsbStartUs,(uint64_t(ev)<<32)|setup);
            nx6_emit(0x1aa,int(state),phy[4],(uint64_t(clocks[8])<<32)|clocks[9]);
        }
    } else nx6_emit(0x1a2,2,0,0);
    __atomic_store_n(&nxLive.finished,1u,__ATOMIC_RELEASE);
    (void)thread_terminate(current_thread());
}
static void nxUsbStart() {
    thread_t th=THREAD_NULL;
    const auto rc=kernel_thread_start(nxUsbWorker,nullptr,&th);
    if (rc==KERN_SUCCESS && th!=THREAD_NULL)thread_deallocate(th);
    else nx6_emit(0x1a2,3,unsigned(rc),0);
}
#endif
