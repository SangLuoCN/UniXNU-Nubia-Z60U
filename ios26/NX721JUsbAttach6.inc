// SPDX-License-Identifier: BSD-2-Clause-Patent
// Same checked APPs aperture and transport lock as K80 v370. One owner for
// this boot. Never release/reuse DMA, tables or bank after programming begins.
#include "NX721JUsbDomain6.h"
static NxUsb6::DomainOwner nxUsbDomain;
static bool nxUsbMissing;
static vm_offset_t nxAppsBase,nxDwcBase;
static uint64_t nxUsbBus;
static unsigned nxUsbFaultLogged;

static bool nxDwcStopped() {
    if (!nxDwcBase || !nxAppsBase) return false;
    const auto gctl=ml_io_read32(nxDwcBase+0xc110);
    const auto ctl=ml_io_read32(nxDwcBase+0xc704);
    const auto sts=ml_io_read32(nxDwcBase+0xc70c);
    return ((gctl>>12)&3u)==2 && !(ctl&(3u<<30)) && (sts&(1u<<22));
}

static ArmSmmu4KStatus nxUsbAttach(NxUsb6::Page buffer) {
    using namespace NxUsb6;
    auto &owner=nxUsbDomain;
    owner.phase=10;
    uintptr_t inherited=0;
    if (!preemption_enabled() || ml_at_interrupt_context() || !ml_get_interrupts_enabled() ||
        displayAperture338.snapshot(inherited)!=ZornDisplaySmmu336::Observed ||
        !inherited || !gHost.lock || !nxDwcStopped()) return ArmSmmu4KBusy;
    owner.region={reinterpret_cast<volatile unsigned char *>(nxAppsBase),ApertureBytes};
    if (ArmSmmu4KBindMmio(&owner.region,&owner.io)!=ArmSmmu4KSuccess) return ArmSmmu4KArgument;
    owner.phase=11;
    static IOBufferMemoryDescriptor *tableOwner;
    if (tableOwner) return ArmSmmu4KBusy;
    auto pages=IOBufferMemoryDescriptor::inTaskWithOptions(kernel_task,
        IOOptionBits(kIODirectionInOut)|IOOptionBits(kIOMemoryPhysicallyContiguous)|
        IOOptionBits(kIOMemoryMapperNone),CpuPageBytes,CpuPageBytes);
    if (!pages) return ArmSmmu4KCapacity;
    IOByteCount length=0;
    Page page{static_cast<uint8_t *>(pages->getBytesNoCopy()),
              pages->getPhysicalSegment(0,&length,kIOMemoryMapperNone)};
    if (length<CpuPageBytes || !valid(page)) return ArmSmmu4KArgument;
    bzero(page.cpu,CpuPageBytes);
    tableOwner=pages.detach();
    owner.phase=12;
    auto *lock=gHost.lock;
    uint64_t deadline=0;
    clock_interval_to_deadline(250,kMillisecondScale,&deadline);
    bool held=false;
    while (mach_absolute_time()<deadline && !(held=IOLockTryLock(lock))) IOSleep(2);
    if (!held) return ArmSmmu4KBusy;
    struct Unlock {IOLock *l; ~Unlock(){IOLockUnlock(l);}} guard{lock};
    if (mach_absolute_time()>=deadline || !gHost.ready || gHost.poisoned ||
        gHost.smmu!=inherited || gHost.cb<=inherited) return ArmSmmu4KBusy;
    owner.phase=13;
    const auto geometry=ml_io_read32(inherited+0x24);
    const auto offset=gHost.cb-inherited;
    if (geometry!=0x60000047 || offset<0x80000 || offset%PageBytes ||
        ml_io_read32(nxAppsBase+0x24)!=geometry) return ArmSmmu4KUnsupported;
    const unsigned ufs=(offset-0x80000)/PageBytes;
    if (ufs>=ContextCount) return ArmSmmu4KBadRange;
    return owner.attach(ufs,buffer,page,nxDwcStopped,cacheCivac);
}

// After reset, before the event ring or any endpoint is started. Keep the
// CPU physical address for cache maintenance. Only DWC3 sees the IOVA.
extern "C" int nx6_usb_bus(vm_offset_t va,uint64_t pa,unsigned size,uint64_t *bus) {
    if (!bus || !va || !pa || size!=NxUsb6::DataSize || nxUsbBus || !nxDwcStopped()) return 0;
    if (!nxUsbMissing) {
        nxUsbBus=pa;
    } else {
        const auto rc=nxUsbAttach({reinterpret_cast<uint8_t *>(va),pa});
        const auto &d=nxUsbDomain.plan.domains[0];
        const auto &s=nxUsbDomain.stats;
        auto pack=[](unsigned i,unsigned j,unsigned k,unsigned l) {
            return (uint64_t(i)<<48)|(uint64_t(j)<<32)|(uint64_t(k)<<16)|l;
        };
        nx6_emit(0x1ab,0,pack(s.valid,s.invalid,s.clean,s.reset),
                 pack(s.residue,s.unknown,s.slotRank,s.bankRank));
        nx6_emit(0x1ac,0,pack(s.occupied,s.enabled,s.asid,s.ctl),
                 pack(s.tables,s.fsr,s.actlr,s.eligible));
        nx6_emit(0x1ad,int(s.foreign),(uint64_t(s.invalidExample)<<32)|s.idleCtl,
                 (uint64_t(s.idleActlr)<<32)|d.originalS2cr);
        nx6_emit(0x1ae,0,pack(s.zeroAux,s.observedAux,s.otherAux,s.eligible),
                 (uint64_t(s.bankRank?d.originalActlr:UINT32_MAX)<<32)|nxUsbDomain.auxRead);
        nx6_emit(0x1af,0,(uint64_t(nxUsbDomain.programPhase)<<32)|nxUsbDomain.programFlags,
                 nxUsbDomain.programFault);
        const auto &o=nxUsbDomain;
        nx6_emit(0x1b0,0,pack(s.idleZero,s.idleNonzero,s.stageOne,s.stageTwoReset),
                 (uint64_t(s.idleAnd)<<32)|s.idleOr);
        nx6_emit(0x1b1,0,(uint64_t(o.phase>=3 && o.phase<=9 ? d.originalContext.sctlr : UINT32_MAX)<<32)|o.offRead,
                 (uint64_t(o.expectedCtl)<<32)|o.activeCtl);
        nx6_emit(0x1b2,0,(uint64_t(o.changedFields)<<32)|(o.controlStep<<16)|o.streamPhase,
                 (uint64_t(o.streamBefore)<<32)|o.streamFenced);
        nx6_emit(0x1a6,int(rc),nxUsbDomain.phase,(uint64_t(d.route.slot)<<32)|d.bank);
        if (rc!=ArmSmmu4KSuccess || !nxUsbDomain.healthy()) return 0;
        nxUsbBus=NxUsb6::Window;
    }
    *bus=nxUsbBus;
    return 1;
}
extern "C" int nx6_usb_dma_ok(void) {
    if (!nxUsbBus) return 0;
    if (!nxUsbMissing || nxUsbDomain.healthy()) return 1;
    if (!__atomic_exchange_n(&nxUsbFaultLogged,1u,__ATOMIC_RELAXED))
        nx6_emit(0x1a7,1,nxUsbDomain.phase,nxUsbDomain.fault);
    return 0;
}
