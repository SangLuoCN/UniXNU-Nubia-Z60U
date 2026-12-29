// Included once, inside ZornUfsCore26 after its normal persistent Data store.
static_assert(kZornUnixnuFirst == 107224832ULL && kZornUnixnuLast == 124002047ULL);
static_assert(NxTrace::Base == kZornUnixnuFirst + 57ULL * 262144);
static_assert(ZornRootWindow26::AbsoluteByteStart + ZornRootWindow26::Bytes <
              uint64_t(NxTrace::Base)*4096);
static_assert(NxTrace::Base + NxTrace::Count < writableFirst &&
              writableFirst == 122691328 && NxTrace::Base > ZornPlatformGpt26::LogLba);
extern "C" bool zorn26_platform_recovery_ready(void);
extern "C" uint64_t zorn26_platform_trial_remaining_us(void);
extern "C" bool zorn26_platform_trial_admit(void);
namespace {
struct NxPublished { NxTrace::Event event; unsigned ready; };
static NxPublished nxQueue[NxTrace::MaxEvents];
static unsigned nxClaim, nxDropped, nxStarted, nxStopped;
static unsigned nxFirst, nxPrevious;
alignas(64) static NxTrace::Frame nxFrame;
alignas(64) static uint8_t nxReadback[4096];
static const uint8_t nxZero[4096]={};

static uint64_t nxTime(void) {
    uint64_t rem=zorn26_platform_trial_remaining_us();
    return rem <= 300000000ULL ? 300000000ULL-rem : 0;
}
static bool nxContext(void) {
    return zorn26_platform_recovery_ready() && zorn26_platform_trial_remaining_us()>1500000 &&
           preemption_enabled() && !ml_at_interrupt_context() && ml_get_interrupts_enabled() &&
           gHost.ready && gHost.lock && gHost.virt && gHost.hc && !gHost.poisoned &&
           !gLogArmed && !gLogEnabled && !gRecoveryArmed;
}
static bool nxWriteLocked(void) {
    if (!nxContext() || nx6Issued || nx6Slot>=NxTrace::Count ||
        !NxTrace::valid(nxFrame,nx6Id,nx6Slot,nxFirst,nxPrevious) ||
        !validateRetainedGptLocked()) return false;
    const uint32_t lba=NxTrace::Base+nx6Slot;
    if (read4kLocked(0,lba,1,nxReadback)!=kIOReturnSuccess ||
        memcmp(nxReadback,nxZero,sizeof(nxReadback)) || !nxContext()) return false;
    uint8_t packet[10];
    NxTrace::cdb(packet,nx6Slot);
    uint32_t scsi=0xffff;
    if (!hostClearUcd()) return false;
    memcpy(gHost.virt+kDataOffset,&nxFrame,sizeof(nxFrame));
    nx6Issued=true;
    IOReturn result=hostScsiDir(0,packet,sizeof(packet),1,4096,2000000,&scsi);
    nx6Issued=false;
    if (result!=kIOReturnSuccess || scsi || gHost.poisoned ||
        read4kLocked(0,lba,1,nxReadback)!=kIOReturnSuccess ||
        memcmp(nxReadback,&nxFrame,sizeof(nxFrame))) return false;
    nxPrevious=nxFrame.checksum;
    nxFirst+=nxFrame.count;
    ++nx6Slot;
    return true;
}

static void nxWriter(void *,wait_result_t) {
    uint64_t last=0;
    while (nx6Slot<NxTrace::Count && zorn26_platform_trial_remaining_us()>2000000) {
        const uint64_t now=nxTime();
        const bool closing=now>=295000000ULL;
        unsigned count=0;
        while (count<NxTrace::Capacity && nxFirst+count<NxTrace::MaxEvents &&
               __atomic_load_n(&nxQueue[nxFirst+count].ready,__ATOMIC_ACQUIRE)) ++count;
        // Batch file events. Even 295 seconds of continuous traffic fits the
        // fixed area. A full queue can also require at most 66 full frames.
        if (!nx6Slot || closing || now-last>=5000000ULL ||
            count==NxTrace::Capacity || (count && now-last>=750000ULL)) {
            memset(&nxFrame,0,sizeof(nxFrame));
            nxFrame.slot=nx6Slot;
            nxFrame.count=count;
            nxFrame.first=nxFirst;
            nxFrame.previous=nxPrevious;
            nxFrame.timeUs=now;
            nxFrame.dropped=__atomic_load_n(&nxDropped,__ATOMIC_RELAXED);
            if (closing && count<NxTrace::Capacity) nxFrame.flags|=1;
            if (nx6Slot+1==NxTrace::Count || nxFirst+count==NxTrace::MaxEvents) nxFrame.flags|=2;
            for (unsigned j=0;j<count;j++) nxFrame.events[j]=nxQueue[nxFirst+j].event;
            NxTrace::seal(nxFrame,nx6Id);
            if (!nxContext()) break;
            IOLockLock(gHost.lock);
            bool wrote=nxWriteLocked();
            IOLockUnlock(gHost.lock);
            if (!wrote || nxFrame.flags) break;
            last=now;
        }
        IOSleep(150);
    }
    __atomic_store_n(&nxStopped,1u,__ATOMIC_RELEASE);
    (void)thread_terminate(current_thread());
}
}

// Never submit I/O in the syscall, filesystem or exec paths. Bounded, no allocations.
extern "C" void nx6_emit(unsigned code,int error,uint64_t a,uint64_t b) {
    if (__atomic_load_n(&nxStopped,__ATOMIC_ACQUIRE)) return;
    static unsigned files, other;
    const bool file=code==0x124;
    // Reserve capacity for the activation result even with a noisy child.
    if ((file && __atomic_add_fetch(&files,1u,__ATOMIC_RELAXED)>6000) ||
        (!file && code>=0x100 && code!=0x118 && code!=0x119 && code!=0x11a &&
         __atomic_add_fetch(&other,1u,__ATOMIC_RELAXED)>1700)) {
        __atomic_fetch_add(&nxDropped,1u,__ATOMIC_RELAXED);
        return;
    }
    if (__atomic_load_n(&nxClaim,__ATOMIC_RELAXED)>=NxTrace::MaxEvents) {
        __atomic_fetch_add(&nxDropped,1u,__ATOMIC_RELAXED);
        return;
    }
    unsigned pos=__atomic_fetch_add(&nxClaim,1u,__ATOMIC_RELAXED);
    if (pos>=NxTrace::MaxEvents) { __atomic_fetch_add(&nxDropped,1u,__ATOMIC_RELAXED);return; }
    auto &x=nxQueue[pos];
    x.event={nxTime(),code,error,a,b};
    __atomic_store_n(&x.ready,1u,__ATOMIC_RELEASE);
}

extern "C" void nx6_start(void) {
    unsigned clear=0;
    if (!__atomic_compare_exchange_n(&nxStarted,&clear,1u,false,__ATOMIC_ACQ_REL,__ATOMIC_ACQUIRE)) return;
    int seconds=0;
    if (!zorn26_platform_trial_admit() || !nxContext() || native_ufs_store_mode()!=2 ||
        !PE_parse_boot_argn("zorn26_trial_seconds",&seconds,sizeof(seconds)) || seconds!=300) return;
    nx6_emit(0x100,0,NxTrace::Base,NxTrace::Count);
    thread_t thread=THREAD_NULL;
    if (kernel_thread_start(nxWriter,nullptr,&thread)==KERN_SUCCESS && thread!=THREAD_NULL)
        thread_deallocate(thread);
    else __atomic_store_n(&nxStopped,1u,__ATOMIC_RELEASE);
}
