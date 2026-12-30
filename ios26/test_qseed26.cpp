// SPDX-License-Identifier: BSD-2-Clause-Patent
#include <cassert>
#include <initializer_list>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <cmath>
#include "NX721JQseed26.h"

int main() {
    using namespace NxQseed26;
    uint32_t input[V::Words]={V::Observed};
    for(unsigned i=0;i<2;++i){
        auto *p=input+1+i*V::PipeWords;
        p[V::SourceSize]=p[V::DestinationSize]=pair(Tile,PanelHeight);
        p[V::SourceOrigin]=p[V::DestinationOrigin]=i*Tile;
        p[V::Address]=0xe3940000;p[V::Stride]=PanelPitch;p[V::Format]=0x237ff;
        p[V::Unpack]=0x03020001;p[V::Operation]=0x80000000;p[V::ScalerVersion]=0x3003;
    }
    Configuration plan{};
    Layout surface{4864,4864ull*Height};
    assert(build(input,surface,plan));
    const Configuration expected=plan;
    for(auto invalid:{Layout{4464,0x3000000},Layout{4824,4824ull*Height-1},
                      Layout{65536,~0ull},Layout{4865,0x3000000}}){
        assert(!build(input,invalid,plan));
        assert(!memcmp(&plan,&expected,sizeof(plan)));
    }
    for(unsigned i=0;i<2;i++){
        for(auto k:{V::Address,V::SourceSize,V::SourceOrigin,V::Stride,V::Format,V::Unpack,
                    V::Operation,V::MultiRect,V::ScalerVersion,V::ScalerMode,V::DestinationSize,V::DestinationOrigin}){
            uint32_t &v=input[1+i*V::PipeWords+k];
            v^=1;
            assert(!build(input,surface,plan));
            assert(!memcmp(&plan,&expected,sizeof(plan)));
            v^=1;
        }
    }
    uint32_t previous=0;
    for(unsigned x=0;x<PanelWidth;++x){
        const auto *p=plan.pipes[x/Tile];
        auto start=p[1].value, width=p[0].value & 0xffff;
        assert(p[15].value==p[16].value && p[16].value==Step);
        auto phase=start*PhaseOne+p[11].value+(x%Tile)*p[15].value;
        assert(!x || phase-previous==Step);
        assert(phase/PhaseOne+1<start+width && start+width<=Width);
        assert(std::fabs(double(phase)/PhaseOne-(Width/2.+(int(x)-int(Tile))*1311./1240.))<0.0002);
        previous=phase;
    }
    for(unsigned y=0;y<PanelHeight;++y) {
        uint64_t phase=uint64_t(y)*Step;
        assert(phase/PhaseOne+1<Height);
        assert(std::fabs(double(phase)/PhaseOne-y*1311./1240.)<0.001);
    }
    puts("PASS Q21 single scale, seamless split, 1116 columns and 2480 rows, stride and inherited-state rejection");
}
