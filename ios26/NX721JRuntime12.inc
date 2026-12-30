// SPDX-License-Identifier: BSD-2-Clause-Patent
// Runs in the K80 owner TU to keep the publisher's existing single-thread
// gate, ACKs, CP test and real service registration. No dependence on DTR.
#include "NX721JPower12.h"
extern "C" void nx6_emit(unsigned,int,uint64_t,uint64_t);
namespace {
static unsigned nxChosen12=0;  // zero means no confirmed SoC identity
static unsigned nxTemperature12=0; // 1 fresh, 2 fail closed
static unsigned nxGuardArmed12=0;
static uint64_t nxFresh12=0;

static int nxReadSku12() {
    using namespace NxPower12;
    auto descriptor=IODeviceMemory::withRange(SmemBase,SmemBytes);
    if(!descriptor)return -11;
    auto map=descriptor->map(kIOMapAnywhere|kIOMapInhibitCache|kIOMapReadOnly);
    if(!map || !map->getVirtualAddress() || map->getLength()!=SmemBytes ||
       map->getPhysicalAddress()!=SmemBase || !(map->getMapOptions()&kIOMapReadOnly) ||
       (map->getMapOptions()&kIOMapCacheMask)!=kIOMapInhibitCache)return -12;
    auto address=map->getVirtualAddress();
    const auto word=[](void *ctx,uint32_t offset,uint32_t *v)->int {
        if((offset&3) || offset>SmemBytes-4)return 0;
        *v=ml_io_read32(*static_cast<const mach_vm_address_t *>(ctx)+offset);
        return 1;
    };
    uint32_t code=0;
    int rc=NxPower12::select(word,&address,code);
    if(rc)return rc;
    const auto chosen=bin(code);
    const auto &cfg=profile[chosen];
    nx6_emit(0x1e2,0,(uint64_t(code)<<32)|chosen,(uint64_t(cfg.hz)<<32)|cfg.bus);
    __atomic_store_n(&nxChosen12,chosen+1,__ATOMIC_RELEASE);
    return 0;
}

static bool nxCool12() {
    return __atomic_load_n(&nxTemperature12,__ATOMIC_ACQUIRE)==1 &&
        ZornTsensGuard442::fresh(__atomic_load_n(&nxFresh12,__ATOMIC_ACQUIRE),mach_absolute_time());
}
static void nxMonitor12(void *, wait_result_t) {
    namespace T=ZornTsens441;
    namespace G=ZornTsensGuard442;
    G::Policy policy{};
    OSPtr<IOMemoryMap> maps[3]{};
    for(unsigned i=0;i<3;i++){
        auto mem=IODeviceMemory::withRange(T::Banks[i].address,T::MappingBytes);
        if(mem)maps[i]=mem->map(kIOMapAnywhere|kIOMapReadOnly|kIOMapInhibitCache);
        if(!maps[i] || !maps[i]->getVirtualAddress() ||
           maps[i]->getLength()!=T::MappingBytes || maps[i]->getPhysicalAddress()!=T::Banks[i].address ||
           !(maps[i]->getMapOptions()&kIOMapReadOnly)) {
            nx6_emit(0x1e3,-1,i,0);
            __atomic_store_n(&nxTemperature12,2u,__ATOMIC_RELEASE);
            (void)thread_terminate(current_thread());
            return;
        }
    }
    for(unsigned seq=1;;++seq){
        auto sample=T::sample([&](unsigned bank,unsigned off){
            return ml_io_read32(maps[bank]->getVirtualAddress()+off);
        },zornTsensTimeUS441,[]{IOSleep(1);});
        const bool armed=__atomic_load_n(&nxGuardArmed12,__ATOMIC_ACQUIRE)!=0;
        bool complete=sample.cpu.count==19 && sample.gpu.count==8;
        uint64_t expires=0;
        clock_interval_to_deadline(G::SensorTimeoutMS,NSEC_PER_MSEC,&expires);
        auto stop=policy.observe(sample,mach_absolute_time(),expires,armed);
        // Keep the software stop below the inherited 105 C cutoff.
        if(sample.cpu.hottest>=920 || sample.gpu.hottest>=920)stop=G::Stop::Hot;
        zorn26_tsens_publish(sample.cpu.hottest,sample.gpu.hottest,complete?1u:0u);
        if(stop!=G::Stop::None || (!armed && seq>=16 && !complete)){
            __atomic_store_n(&nxTemperature12,2u,__ATOMIC_RELEASE);
            nx6_emit(0x1e3,stop==G::Stop::Hot?1:2,sample.pack(seq),armed);
            if(__atomic_load_n(&nxGuardArmed12,__ATOMIC_ACQUIRE))houji26_reset_recovery();
            break;
        }
        if(complete) {
            __atomic_store_n(&nxFresh12,policy.coolUntil,__ATOMIC_RELEASE);
            __atomic_store_n(&nxTemperature12,1u,__ATOMIC_RELEASE);
        }
        // Periodic records share the existing finite trace. Keep them sparse.
        if(seq==1 || !(seq%80))nx6_emit(0x1e3,0,sample.pack(seq),armed);
        IOSleep(T::SamplePeriodMS);
    }
    (void)thread_terminate(current_thread());
}
}

// Never accept a user-specified bin number or an arbitrary GPU table.
extern "C" bool nx12PowerBin(unsigned *out) {
    const unsigned n=__atomic_load_n(&nxChosen12,__ATOMIC_ACQUIRE);
    if(!out || n<1 || n>2 || !nxCool12())return false;
    *out=n-1;
    return true;
}

extern "C" bool nx12PrepareRun() {
    unsigned enabled=0,legacy=0;
    if(!PE_parse_boot_argn("nx721j-native",&enabled,sizeof(enabled)) || enabled!=1 ||
       PE_parse_boot_argn("zorn26_gpu_cdc",&legacy,sizeof(legacy)) ||
       !preemption_enabled() || ml_at_interrupt_context() || !ml_get_interrupts_enabled() ||
       !zorn26_platform_recovery_ready() || !nx721jInheritedVideo(PE_state.video))return false;
    bool bound=false;
    for(unsigned wait=0;wait<400;++wait){
        auto *actual=__atomic_load_n(&rootLookupOwner,__ATOMIC_ACQUIRE);
        if(actual) {
            const auto root=actual->readStatus();
            if(root.phase==ZornUfsOwner26::Phase::RootRefused)return false;
            if(root.phase==ZornUfsOwner26::Phase::RootRegistered &&
               root.rootBindReturned && root.root.registrationReturned &&
               root.root.device!=static_cast<dev_t>(-1)) {bound=true;break;}
        }
        IOSleep(25);
    }
    if(!bound){nx6_emit(0x1e4,-1,0,0);return false;}
    const int rc=nxReadSku12();
    if(rc){nx6_emit(0x1e2,rc,0,0);return false;}
    thread_t t=THREAD_NULL;
    auto raw=kernel_thread_start(nxMonitor12,nullptr,&t);
    if(raw!=KERN_SUCCESS || !t){nx6_emit(0x1e4,-2,raw,0);return false;}
    thread_deallocate(t);
    for(unsigned wait=0;wait<200;++wait) {
        if(nxCool12())break;
        if(__atomic_load_n(&nxTemperature12,__ATOMIC_ACQUIRE)==2)return false;
        IOSleep(25);
    }
    if(!nxCool12())return false;
    unsigned empty=0;
    if(!__atomic_compare_exchange_n(&zornProgress201.state,&empty,1u,false,__ATOMIC_ACQ_REL,__ATOMIC_ACQUIRE))return false;
    __atomic_store_n(&nxGuardArmed12,1u,__ATOMIC_RELEASE);
    if(!nxCool12())return false;
    nx6_emit(0x1e4,0,1,0);
    return true;
}

extern "C" unsigned nx12FinishRun(bool submitted) {
    auto &p=zornProgress201;
    unsigned actual=0;
    if(submitted && nxCool12()) {
        uint64_t deadline=0;
        clock_interval_to_deadline(30,NSEC_PER_SEC,&deadline);
        const bool ready=zorn_gpu_early_wait252(deadline,zorn26_gmu_deferred_ready252,
            []{return mach_absolute_time();},[]{IOSleep(10);});
        if(ready && nxCool12()){
            __atomic_store_n(&p.worker,current_thread(),__ATOMIC_RELEASE);
            __atomic_store_n(&p.state,2u,__ATOMIC_RELEASE);
            if(zorn26_gpu_diagnostic_gate203(1))actual=zorn26_gmu_validate_smr_after_checkpoint();
            __atomic_store_n(&p.worker,THREAD_NULL,__ATOMIC_RELEASE);
        }
    }
    __atomic_store_n(&p.result,actual,__ATOMIC_RELAXED);
    __atomic_store_n(&p.state,actual==88?3u:5u,__ATOMIC_RELEASE);
    nx6_emit(0x1e5,actual==88?0:-1,actual,
        (uint64_t(zorn26_gmu_stream_activation_snapshot())<<32)|
        __atomic_load_n(&p.gate.acknowledged,__ATOMIC_ACQUIRE));
    return actual;
}
