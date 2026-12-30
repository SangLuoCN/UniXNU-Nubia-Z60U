// SPDX-License-Identifier: BSD-2-Clause-Patent
// Only called while the actual display bus and rail references are held.
extern "C" bool nx12ReadDisplayGcc(IOService *platform,uint32_t &value) {
    if(!platform || platform!=IOService::getPlatform() || !preemption_enabled() || ml_at_interrupt_context())return false;
    auto dev=IODeviceMemory::withRange(0x127000,0x10);
    if(!dev)return false;
    auto map=dev->map(kIOMapAnywhere|kIOMapInhibitCache|kIOMapReadOnly);
    if(!map || !map->getVirtualAddress() || map->getLength()!=0x10 ||
       !(map->getMapOptions()&kIOMapReadOnly) || map->getPhysicalAddress()!=0x127000)return false;
    value=ml_io_read32(map->getVirtualAddress()+4);
    return true;
}

extern "C" void nx12ObserveHeld(IOService *platform)
{
    namespace H=ZornDpuHandoff321;
    namespace T=ZornDisplayTiming318;
    uint32_t front=0,stride=0;
    if (!platform || platform!=IOService::getPlatform() || !preemption_enabled() || ml_at_interrupt_context())return;
    if (!nx11Video(&front,&stride)) { nx6_emit(0x1d8,1,0,0); return; }
    // SM8650 register windows checked against the selected NX FDT at build time.
    // Only the fixed K80 observer offsets are admitted. No register writes.
    constexpr T::Range ranges[]={{0x127000,16},T::Windows[1],T::Windows[2],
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
    namespace C=ZornDisplayClockRead334;
    namespace Held=ZornDisplayHeldTiming335;
    auto clock=[&](C::Bank bank,uint32_t off,uint32_t &v){
        return read(bank==C::Bank::Gcc?0:1,off,v);
    };
    auto check=[&](uint32_t (&state)[T::Words]){
        uint32_t samples[C::Words]{};
        const auto status=Held::checkedClock(clock,samples);
        state[T::GccAhb]=samples[C::GccAhbBefore];
        state[T::CoreDomain]=samples[C::Domain];
        state[T::CoreDomainConfig]=samples[C::DomainConfig];
        state[T::AhbClock]=samples[C::Ahb];
        state[T::MdpClock]=samples[C::Mdp];
        state[T::VsyncClock]=samples[C::Vsync];
        if(status!=Held::Result::Observed) {
            nx6_emit(0x1ea,int(status),nx11Pair(samples[C::GccAhbBefore],samples[C::GccAxi]),
                nx11Pair(samples[C::Domain],samples[C::DomainConfig]));
            return T::Result::UnstablePower;
        }
        return T::Result::Observed;
    };
    auto mdp=[&](uint32_t off,uint32_t &v){return read(3,off,v);};
    uint32_t obs[H::Words]{};
    H::sampleChecked(check,mdp,0,front,stride,obs);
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
            return check(state)==T::Result::Observed;};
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
    auto interface=[&](uint32_t off,uint32_t &v){return read(2,off,v);};
    for(unsigned i=0;i<3;++i) {
        if(i)IOSleep(60);
        Held::Counters c{};
        auto status=Held::sample(clock,interface,c);
        nx6_emit(0x1dc,status==Held::Result::Observed?int(T::Result::Observed):0,
            nx11Pair(c.intfFrames,c.mdpFrames),nx11Pair(c.lineCount,c.tearCount));
        if(status!=Held::Result::Observed)break;
    }
}
