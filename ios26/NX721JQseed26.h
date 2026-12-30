// SPDX-License-Identifier: BSD-2-Clause-Patent
// NX721J adaptation of K80 ZornQseedScanout.h. Describe a transaction only.
// The caller must separately prove ownership, IOVA range, coherency and fences.
#pragma once
#include "ZornQseedScanout.h"
namespace NxQseed26 {
using ZornQseedScanout::Configuration;
using ZornQseedScanout::RegisterValue;
using ZornQseedScanout::PhaseOne;
using ZornQseedScanout::PipeRegisters;
using ZornQseedScanout::pair;
namespace V = ZornVigMediaGeometry;
constexpr unsigned Width=1206, Height=2622, PanelWidth=1116, PanelHeight=2480;
constexpr unsigned Tile=PanelWidth/2, PanelPitch=PanelWidth*4, SourcePitchMin=Width*4;
// One Q21 step for both axes. Derive both pipes from the same centre so the
// second starts exactly at source x=603. The discarded columns are symmetric.
constexpr uint32_t Step=(uint64_t(PhaseOne)*Height+PanelHeight/2)/PanelHeight;
constexpr uint32_t Centre=Width/2*PhaseOne;
constexpr uint32_t Start=Centre-Tile*Step;
static_assert(Step>PhaseOne && Start/PhaseOne==13 && Start+Tile*Step==Centre);
struct Layout {
    uint32_t pitch;
    uint64_t bytes;
    bool valid() const {
        return pitch>=SourcePitchMin && pitch<=0xffffu && !(pitch&3) &&
            bytes>=uint64_t(pitch)*Height;
    }
};
// Explicit qualification of the *inherited* panel. Neither 0xfd800000 nor
// the physical pitch is an acceptable default for a logical back surface.
inline bool build(const uint32_t (&inherited)[V::Words], Layout surface,
                  Configuration &output) {
    constexpr auto unity=pair(Tile, PanelHeight);
    if (!surface.valid() || inherited[0]!=V::Observed) return false;
    Configuration config{};
    for(unsigned i=0;i<2;++i) {
        const auto *r=inherited+1+i*V::PipeWords;
        const auto x=i*Tile;
        if(r[V::SourceSize]!=unity || r[V::DestinationSize]!=unity ||
           r[V::SourceOrigin]!=x || r[V::DestinationOrigin]!=x ||
           r[V::Address]!=0xe3940000 || r[V::Stride]!=PanelPitch ||
           r[V::Format]!=0x237ff || r[V::Unpack]!=0x03020001 ||
           r[V::Operation]!=0x80000000 || r[V::MultiRect] ||
           r[V::ScalerVersion]!=0x3003 || r[V::ScalerMode]) return false;
        const auto base=ZornDpuHandoff321::PipeOffsets[i];
        const auto q=base+V::Qseed;
        const auto first=Start+x*Step, left=first/PhaseOne;
        const auto end=(first+(Tile-1)*Step)/PhaseOne+2;
        if(end>Width || left>=end)return false;
        const auto size=pair(end-left,Height), phase=first%PhaseOne;
        constexpr uint32_t mode=(1u<<31)|(1u<<29)|(3u<<16)|(1u<<14)|(1u<<10)|1u;
        const RegisterValue plan[]={
            {base,size},{base+8,left},
            {base+0x100,0},{base+0x104,0},{base+0x108,size},
            {base+0x110,0},{base+0x114,0},{base+0x118,size},
            {base+0x120,0},{base+0x124,0},{base+0x128,size},
            {q+0x90,phase},{q+0x94,0},{q+0x98,phase},{q+0x9c,0},
            {q+0x10,Step},{q+0x14,Step},{q+0x18,Step},{q+0x1c,Step},
            {q+0x20,0x02040204},{q+0x40,size},{q+0x44,size},{q+0x48,unity},{q+4,mode}
        };
        static_assert(sizeof(plan)/sizeof(plan[0])==PipeRegisters);
        for(unsigned j=0;j<PipeRegisters;++j)config.pipes[i][j]=plan[j];
    }
    output=config;
    return true;
}
}
