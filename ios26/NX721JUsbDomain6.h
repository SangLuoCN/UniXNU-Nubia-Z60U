// SPDX-License-Identifier: BSD-2-Clause-Patent
// Single-owner USB adaptation of K80's FT3683 APPs SMMU lease.
// Only an exact, previously absent 0x40 may be attached. No changes to
// global policy, inherited translations or the UFS DMA domain.
#pragma once
#include "NX721JUsbSelect6.h"
namespace NxUsb6 {

constexpr unsigned DataSize=0x84000, WireBytes=0x3000;
static_assert(Window+WireBytes<=WindowLimit);
struct DomainOwner {
    ArmSmmu4KMmio region{};
    ArmSmmu4KIo io{};
    Plan plan{};
    Census stats{},recheck{};
    ArmSmmu4KConfig config{};
    ArmSmmu4KResult tables{};
    ArmSmmu4KRange ranges[2]{};
    ArmSmmu4KContextConfig context{};
    ArmSmmu4KStreamState streams{};
    unsigned phase=0;
    bool attempted=false,active=false;
    uint32_t fault=0;
    uint32_t programPhase=0,programFault=0,programFlags=0;
    uint32_t auxRead=UINT32_MAX;
    uint32_t offRead=UINT32_MAX,expectedCtl=0,activeCtl=UINT32_MAX;
    uint32_t streamBefore=UINT32_MAX,streamFenced=UINT32_MAX;
    uint32_t changedFields=0,streamPhase=0,controlStep=0;
    bool firstDisable=true;
    size_t cb() const {return plan.contextBase+plan.domains[0].bank*PageBytes;}
    bool idleStable() {
        const auto &d=plan.domains[0];
        ArmSmmu4KContextImage now{};
        uint32_t fsr=0,global=0;
        return readImage(io,plan.contextBase,d.bank,now) && disabled(now.sctlr) &&
               sameImage(now,d.originalContext) && auxStable() &&
               !io.read32(io.cookie,cb()+0x58,&fsr) && !fsr &&
               !io.read32(io.cookie,0x48,&global) && !global;
    }
    // Interpose only on the USB lease. Check the very first disable before
    // the common programmer can update CBAR, TTBR or any control fields.
    // Subsequent writes, including the original error cleanup, stay native.
    ArmSmmu4KIo programmingIo() {
        return {this,io.register_bytes,
            [](void *c,size_t a,uint32_t *v) {
                const auto &b=static_cast<DomainOwner *>(c)->io;
                return b.read32(b.cookie,a,v);
            },
            [](void *c,size_t a,uint64_t *v) {
                const auto &b=static_cast<DomainOwner *>(c)->io;
                return b.read64(b.cookie,a,v);
            },
            [](void *c,size_t a,uint32_t v) -> int {
                auto &o=*static_cast<DomainOwner *>(c);
                const auto &b=o.io;
                if (!o.firstDisable) {
                    if (a==o.cb() && (v&TranslationEnabled))o.controlStep=3;
                    return b.write32(b.cookie,a,v);
                }
                if (a!=o.cb() || v!=0 || !o.idleStable()) return -1;
                o.firstDisable=false;o.controlStep=1;
                if (b.write32(b.cookie,a,v) || b.barrier(b.cookie) ||
                    b.read32(b.cookie,a,&o.offRead) || o.offRead!=0) return -1;
                o.controlStep=2;
                return 0;
            },
            [](void *c,size_t a,uint64_t v) {
                const auto &b=static_cast<DomainOwner *>(c)->io;
                return b.write64(b.cookie,a,v);
            },
            [](void *c) {
                const auto &b=static_cast<DomainOwner *>(c)->io;
                return b.barrier(b.cookie);
            }};
    }
    // Report unequal fields as a bitmap, without exporting table addresses.
    static unsigned differences(const ArmSmmu4KContextImage &x,const ArmSmmu4KContextImage &y) {
        return (x.sctlr!=y.sctlr?1u:0u)|(x.cbar!=y.cbar?2u:0u)|
               (x.cba2r!=y.cba2r?4u:0u)|(x.tcr!=y.tcr?8u:0u)|
               (x.tcr2!=y.tcr2?16u:0u)|(x.ttbr0!=y.ttbr0?32u:0u)|
               (x.ttbr1!=y.ttbr1?64u:0u)|(x.mair0!=y.mair0?128u:0u)|
               (x.mair1!=y.mair1?256u:0u);
    }
    bool auxStable() {
        const auto &d=plan.domains[0];
        return !io.read32(io.cookie,plan.contextBase+d.bank*PageBytes+4,&auxRead) &&
               auxRead==d.originalActlr;
    }

    // USB is a polling driver. Poll fault status without acknowledging any
    // other client's faults. A fault stops new START commands permanently.
    bool healthy() {
        if (!active || fault) return false;
        const auto &d=plan.domains[0];
        uint32_t fs=0,global=0,smr=0,route=0,current=0;
        if (!auxStable() || io.read32(io.cookie,cb(),&current) ||
            !(current&TranslationEnabled) || current!=activeCtl || io.read32(io.cookie,plan.contextBase+d.bank*PageBytes+0x58,&fs) ||
            io.read32(io.cookie,0x48,&global) ||
            io.read32(io.cookie,0x800+4*d.route.slot,&smr) ||
            io.read32(io.cookie,0xc00+4*d.route.slot,&route) ||
            (fs&0xc00001fe) || global || smr!=(0x80000000u|UsbSid) || route!=d.bank) {
            fault=fs?fs:global?global:UINT32_MAX;
            return false;
        }
        return true;
    }

    template<class Quiet,class Publish>
    ArmSmmu4KStatus attach(unsigned ufs,Page data,Page table,Quiet quiet,Publish publish) {
        if (attempted) return ArmSmmu4KBusy;
        attempted=true;
        phase=1;
        if (!valid(data) || !valid(table) || data.physical>UINT64_MAX-DataSize ||
            table.physical>UINT64_MAX-CpuPageBytes ||
            (table.physical<data.physical+DataSize && data.physical<table.physical+CpuPageBytes) ||
            !io.write32 || !io.write64 || !io.barrier || !quiet()) return ArmSmmu4KArgument;
        phase=2;
        auto rc=select(io,ufs,plan,stats);
        if (rc==ArmSmmu4KCapacity) {
            phase=stats.slotRank?15:stats.bankRank?14:16;
        }
        if (rc!=ArmSmmu4KSuccess) return rc;
        if (plan.id0!=0x4c017e6b || plan.id1!=0x60000047 || plan.id2!=0x5111)
            return ArmSmmu4KUnsupported;
        // 4 KiB granule, 36-bit output from ID2.OAS. Only events and
        // descriptors/control are RW. TX is device-read-only. No RX/panic.
        phase=3;
        config={32,OutputBits,table.physical,3};
        ranges[0]={Window,data.physical,8192,ArmSmmu4KRead|ArmSmmu4KWrite,1,3};
        ranges[1]={Window+8192,data.physical+8192,4096,ArmSmmu4KRead,1,3};
        rc=ArmSmmu4KBuild(&config,ranges,2,reinterpret_cast<uint64_t *>(table.cpu),4,&tables);
        if (rc!=ArmSmmu4KSuccess) return rc;
        const auto &d=plan.domains[0];
        if (tables.leaf_pages!=3 || !tables.table_pages || tables.table_pages>4 ||
            d.route.sid!=UsbSid || d.bank==ufs) return ArmSmmu4KStateMismatch;
        context={&config,nullptr,&tables,nullptr,plan.id0,plan.id2,d.bank,1,0,0,1};
        ArmSmmu4KContextImage image{};
        if ((rc=ArmSmmu4KEncodeContext(&context,&image))!=ArmSmmu4KSuccess) return rc;
        expectedCtl=image.sctlr;
        phase=4;
        publish(data.cpu,CpuPageBytes);
        publish(table.cpu,CpuPageBytes);
        rc=audit(context,ranges,table);
        if (rc!=ArmSmmu4KSuccess) return rc;
        phase=5;
        Plan again{};
        if ((rc=select(io,ufs,again,recheck))!=ArmSmmu4KSuccess) return rc;
        if (!samePlan(plan,again) || !quiet()) return ArmSmmu4KStateMismatch;
        phase=6;
        const auto at=0xc00+d.route.slot*4;
        // Last check immediately before the first modification, while the
        // transport lock is held. Never clear VALID to obtain a free slot.
        uint32_t checkSmr=0,checkRoute=0;
        if (io.read32(io.cookie,at-0x400,&checkSmr) || io.read32(io.cookie,at,&checkRoute) ||
            (checkSmr&0x80000000u) || checkSmr!=d.originalSmr || checkRoute!=d.originalS2cr)
            return ArmSmmu4KStateMismatch;
        streamBefore=checkRoute;
        if (!idleStable()) return ArmSmmu4KStateMismatch;
        // Already faulted slots need no extra programming. In all cases
        // verify FAULT and the inactive SMR before touching the context.
        if ((checkRoute!=Fault && io.write32(io.cookie,at,Fault)) || io.barrier(io.cookie) ||
            io.read32(io.cookie,at,&streamFenced) || streamFenced!=Fault ||
            io.read32(io.cookie,at-0x400,&checkSmr) || checkSmr!=d.originalSmr)
            return ArmSmmu4KIoError;
        ArmSmmu4KStreamResult stream{};
        rc=ArmSmmu4KCheckFaultedStreams(&io,&d.route,1,d.bank,&stream);
        if (rc!=ArmSmmu4KSuccess) return rc;
        phase=7;
        ArmSmmu4KProgramResult program{};
        if (!quiet() || !idleStable()) return ArmSmmu4KStateMismatch;
        auto guarded=programmingIo();
        rc=ArmSmmu4KProgramDisabledContext(&guarded,d.bank,&context,4096,&program);
        if (program.readback_valid) {
            changedFields=differences(image,program.readback);
            activeCtl=program.readback.sctlr;
        } else if (rc!=ArmSmmu4KSuccess && !firstDisable) {
            // The common helper invalidates its success result on failure.
            // An independent observation is diagnostics only, never approval.
            ArmSmmu4KContextImage sample{};
            if (readImage(io,plan.contextBase,d.bank,sample)) {
                activeCtl=sample.sctlr;
                changedFields=differences(image,sample);
            } else changedFields=UINT32_MAX;
        }
        programPhase=program.phase;programFault=program.fault_status;
        programFlags=(program.readback_valid?1u:0u)|(program.tlb_synchronized?2u:0u)|
                     (program.enabled?4u:0u)|(program.disabled_verified?8u:0u);
        if (rc!=ArmSmmu4KSuccess) return rc;
        // The generic validator handles the documented one-way readbacks.
        // Never match an enabled context against its old disabled image.
        if (firstDisable || offRead || !program.readback_valid || !program.enabled ||
            !program.tlb_synchronized || !(activeCtl&TranslationEnabled) ||
            ArmSmmu4KValidateContextReadback(&context,&program.readback)!=ArmSmmu4KSuccess)
            return ArmSmmu4KStateMismatch;
        phase=8;
        if (!quiet()) return ArmSmmu4KBusy;
        if (!auxStable()) return ArmSmmu4KStateMismatch;
        rc=ArmSmmu4KAttachStreams(&io,&streams,&d.route,1,d.bank,&context,&stream);
        streamPhase=stream.phase;
        if (rc!=ArmSmmu4KSuccess) return rc;
        active=true;
        phase=9;
        return healthy()?ArmSmmu4KSuccess:ArmSmmu4KFault;
    }
};
}
