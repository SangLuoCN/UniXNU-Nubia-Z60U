// SPDX-License-Identifier: BSD-2-Clause-Patent
// Called on the independent NX worker, never from the storage or CDC loop.
#include <IOKit/IODeviceMemory.h>
#include "ZornDpuHandoff321.h"
#include "NX721JDpuRoute26.h"
#include "NX721JQseed26.h"
extern "C" bool nx11Video(uint32_t *, uint32_t *);
namespace {
static uint64_t nx11Pair(uint32_t a,uint32_t b) { return (uint64_t(a)<<32)|b; }

static void nx11StreamRoute() {
    using namespace NxDpuRoute26;
    auto mem=IODeviceMemory::withRange(0x15000000u,0x2000);
    if(!mem) {nx6_emit(0x1dd,-1,0,0);return;}
    auto map=mem->map(kIOMapAnywhere|kIOMapReadOnly|kIOMapInhibitCache);
    if(!map || map->getLength()!=0x2000 || map->getPhysicalAddress()!=0x15000000 ||
       !(map->getMapOptions()&kIOMapReadOnly) || !map->getVirtualAddress()){
        nx6_emit(0x1dd,-2,0,0);return;
    }
    Route route{};
    const auto result=sample([&](unsigned off){return ml_io_read32(map->getVirtualAddress()+off);},route);
    nx6_emit(0x1dd,int(result),nx11Pair(route.slot,route.bank),nx11Pair(route.smr,route.s2cr));
}

static void nx11ReadDisplay()
{
    namespace H=ZornDpuHandoff321;
    namespace T=ZornDisplayTiming318;
    uint32_t front=0,stride=0;
    if (!nx11Video(&front,&stride)) { nx6_emit(0x1d8,1,0,0); return; }
    // SM8650 register windows checked against the selected NX FDT at build time.
    // Only the fixed K80 observer offsets are admitted. No register writes.
    constexpr T::Range ranges[]={T::Windows[0],T::Windows[1],T::Windows[2],
                                 {H::Mdp,H::ReadExtent}};
    OSPtr<IOMemoryMap> maps[4]{};
    for(unsigned i=0;i<4;i++) {
        auto mem=IODeviceMemory::withRange(ranges[i].address,ranges[i].bytes);
        if(mem) maps[i]=mem->map(kIOMapAnywhere|kIOMapInhibitCache|kIOMapReadOnly);
        if(!maps[i] || !maps[i]->getVirtualAddress() ||
           maps[i]->getLength()!=ranges[i].bytes || maps[i]->getPhysicalAddress()!=ranges[i].address ||
           !(maps[i]->getMapOptions()&kIOMapReadOnly)) {
            nx6_emit(0x1d8,2,i,0); return;
        }
    }
    auto read=[&](unsigned i,uint32_t off,uint32_t &v)->bool{
        if(i>=4 || (off&3) || off>ranges[i].bytes-4)return false;
        v=ml_io_read32(maps[i]->getVirtualAddress()+off);
        return true;
    };
    auto clocks=[&](T::Window w,uint32_t off,uint32_t &v){
        return unsigned(w)<3 && read(unsigned(w),off,v);
    };
    auto mdp=[&](uint32_t off,uint32_t &v){return read(3,off,v);};
    uint32_t obs[H::Words]{};
    H::sample(clocks,mdp,0,front,stride,obs);
    nx6_emit(0x1d8,int(obs[H::Status]),nx11Pair(front,stride),
             nx11Pair(obs[H::DisplayCtlMask],obs[H::ActiveFetchMask]));
    nx6_emit(0x1d9,0,nx11Pair(obs[H::GccAhb],obs[H::CoreDomain]),
             nx11Pair(obs[H::AhbClock],obs[H::MdpClock]));
    if(obs[H::Status]!=unsigned(T::Result::Observed))return;
    for(unsigned i=0;i<H::PipeCount;++i) {
        if(!(obs[H::ActiveFetchMask]&(1u<<H::FetchBits[i])))continue;
        const auto *p=obs+H::PipeStart+i*H::PipeWords;
        nx6_emit(0x1da,int(i),nx11Pair(p[0],p[1]),nx11Pair(p[2],p[3]));
        nx6_emit(0x1db,int(i),p[4],H::PipeOffsets[i]);
    }
    nx11StreamRoute();
    // Two identical samples of the existing route before calculating a dry
    // QSEED plan. No bank, address, pitch or scaler writes in this profile.
    if(obs[H::DisplayCtlMask]==1 && obs[H::ActiveFetchMask]==0x30000u){
        namespace V=ZornVigMediaGeometry;
        auto active=[&](){uint32_t state[T::Words]{};
            return T::checkClockState(clocks,state)==T::Result::Observed;};
        uint32_t snapshots[2][V::Words]{};
        auto snapshot=[&](uint32_t *values){
            uint32_t intf=0,fetch=0,flush=0;
            auto route=[&](){return active() && mdp(0x160f4,intf) && intf==2 &&
                mdp(0x160fc,fetch) && fetch==0x30000 && mdp(0x16018,flush) && !flush;};
            if(!route())return false;
            for(unsigned pipe=0;pipe<2;pipe++)
                for(unsigned k=0;k<V::PipeWords;++k)
                    if(!mdp(H::PipeOffsets[pipe]+V::Register[k],values[1+pipe*V::PipeWords+k]))return false;
            if(!route())return false;
            values[0]=V::Observed;
            return true;
        };
        const bool stable=snapshot(snapshots[0]) && snapshot(snapshots[1]) &&
             !memcmp(snapshots[0],snapshots[1],sizeof(snapshots[0]));
        if(stable) {
            NxQseed26::Configuration config{};
            constexpr uint32_t modelPitch=4864;
            const bool matches=NxQseed26::build(snapshots[0],{modelPitch,uint64_t(modelPitch)*NxQseed26::Height},config);
            for(unsigned pipe=0;pipe<2;++pipe) {
                auto *p=snapshots[0]+1+pipe*V::PipeWords;
                nx6_emit(0x1e0,int(pipe),nx11Pair(p[V::DestinationSize],p[V::DestinationOrigin]),
                         nx11Pair(p[V::ScalerVersion],p[V::ScalerMode]));
            }
            nx6_emit(0x1e1,matches?0:1,nx11Pair(NxQseed26::Step,NxQseed26::Start),modelPitch);
        }else nx6_emit(0x1e1,2,0,0);
    }else nx6_emit(0x1e1,3,0,0);
    bool stopped=false;
    for(unsigned i=0;i<3 && !stopped;i++) {
        if(i)IOSleep(40);
        uint32_t timing[T::Words]{};
        T::sample(clocks,true,0,timing,stopped);
        nx6_emit(0x1dc,int(timing[T::Status]),
                 nx11Pair(timing[T::InterfaceFrameCount],timing[T::MdpFrameCount]),
                 nx11Pair(timing[T::TearEnable],timing[T::TearReadCount]));
        if(timing[T::Status]!=unsigned(T::Result::Observed))break;
    }
}

static void nx11Observe(bool submitted)
{
    nx11ReadDisplay();
    if(!submitted)return;
    bool board=false,accepted=false,captured=false,rsc=false;
    for(unsigned poll=0;poll<300;++poll) {
        IOSleep(100);
        if(!board) {
            ZornGen7PlatformBoardStatus26 status{};
            if(!zorn26_gpu_board_platform_status(status) || !status.workerReturned)continue;
            const auto &m=status.cpuMemory;
            nx6_emit(0x1d0,int(m.admissionRaw),nx11Pair(m.ownerCreateRaw,m.phase),
                nx11Pair(m.firmwarePrepareCode,(m.prepareReturned?1u:0u)|
                     (m.firmwarePrepareReturned?2u:0u)|(m.zeroPreparedCpuOnly?4u:0u)));
            if(!status.preparationReturned || status.preparationRaw ||
               status.stage.phase!=ZornGen7BoardPreparedPhase26)return;
            board=true;
        }
        if(!accepted) {
            IOReturn raw=kIOReturnNotReady;
            if(!zorn26_gpu_platform_captured_commanddb_submission(raw))continue;
            nx6_emit(0x1d1,int(raw),poll,0);
            if(raw)return;
            accepted=true;
        }
        if(!captured) {
            ZornGen7CommandDbCapturedStatus26 st{};
            if(!zorn26_gpu_platform_captured_commanddb_status(st))continue;
            const auto &s=st.source;
            nx6_emit(0x1d2,int(s.captureRaw),nx11Pair(s.intentRaw,s.constructionRaw),
                     nx11Pair(s.readIntentRaw,s.decoderRaw));
            nx6_emit(0x1d3,int(st.bindingRaw),nx11Pair(st.readerRaw,uint32_t(s.entryCount)),
                     nx11Pair(uint32_t(s.copiedBytes),(s.decoderReturned?1u:0u)|
                              (st.bindingReturned?2u:0u)|(st.dataReady?4u:0u)));
            if(!st.bindingReturned || st.bindingRaw)return;
            captured=true;
        }
        if(!rsc) {
            ZornGen7RscControllerStatus26 s{};
            IOReturn raw=kIOReturnNotReady;
            if(!zorn26_gpu_platform_rsc_controller_read_status(s,raw))continue;
            nx6_emit(0x1d4,int(raw),nx11Pair(s.operationRaw,s.revision),
                     nx11Pair(s.activeMask,s.busyObservedMask));
            if(raw || s.operationRaw)return;
            rsc=true;
        }
        ZornGen7RscManagedStatus26 m{};
        if(!zorn26_gpu_platform_rsc_managed_status(m))continue;
        nx6_emit(0x1d5,int(m.operationRaw),nx11Pair(m.cpuPowerRaw,m.probeRaw),
                 nx11Pair(m.runtimeRaw,m.channelsInitialized));
        nx6_emit(0x1d6,int(m.arcRaw),nx11Pair(m.clockNodesRaw,m.gccRailsRaw),
                 nx11Pair((m.arcReturned?1u:0u)|(m.clockNodesReturned?2u:0u)|
                         (m.gccRailsReturned?4u:0u)|(m.gccReturned?8u:0u)|
                         (m.gpuccReturned?16u:0u)|(m.graphReturned?32u:0u)|(m.listReturned?64u:0u),
                         (m.gccComplete?1u:0u)|(m.gpuccComplete?2u:0u)|
                         (m.graphComplete?4u:0u)|(m.listComplete?8u:0u)));
        return;
    }
    nx6_emit(0x1d7,int(kIOReturnTimeout),board+accepted+captured+rsc,0);
}
} // namespace
