#include <algorithm>
#include <array>
#include <cassert>
#include <cstdio>
#include <cstdint>
#include <vector>
#include "ZornDragTiming26.h"
#include "NX721JFrameStats23.h"
using namespace NxFrameStats23;
int main(){
    ZornDragTiming26 ring{};
    Drag<ZornDragTiming26> reader{};
    std::array<uint32_t,6> output{};
    std::vector<uint32_t> gaps;
    uint64_t now=1;
    ring.present(now,0);ring.present(++now,1);
    unsigned state=77287;
    for(unsigned n=1;n<=1024;++n){
        state=state*1664525u+1013904223u;
        const auto interval=state?state:1u;
        gaps.push_back(interval);
        ring.present(now+=interval,1);
        if(n==1 || n==101 || n==512 || n==1024){
            auto sorted=gaps;std::sort(sorted.begin(),sorted.end());
            assert(reader.snapshot(ring,output.data()));assert(output[0]==sorted.size());
            for(unsigned idx=0;idx<3;idx++){
                unsigned percentile=std::array<unsigned,3>{{50,95,99}}[idx];
                assert(output[1+idx]==sorted[(sorted.size()*percentile+99)/100-1]);
            }
            assert(output[4]==sorted.back() && !output[5]);gaps.clear();
        }
    }
    assert(!ring.consumed);
    ring.present(++now,2);ring.present(now+=6000000,2);ring.present(++now,3);
    assert(reader.snapshot(ring,output.data()) && !output[0]);
    for(unsigned i=0;i<1025;i++)ring.present(++now,3);
    assert(!reader.snapshot(ring,output.data()) && output[5]==1 && !output[0]);
    ring.present(++now,3);ring.slots[ring.mark()%1024]=0;
    assert(!reader.snapshot(ring,output.data()) && output[5]==1 && !output[0]);
    reader.cursor=ring.published=0xfffffffeu;
    ring.present(now+=11000,3);ring.present(now+=9000,3);
    assert(reader.snapshot(ring,output.data()) && output[0]==2 && output[2]==11000);
    std::vector<uint32_t> pixels(1116*2480);
    Rotation rotation{};
    auto report=[&](unsigned color,unsigned contact){
        std::fill(pixels.begin(),pixels.end(),color);
        rotation.note(reinterpret_cast<uint8_t*>(pixels.data()),pixels.size()*4,4464,1116,2480,contact,true);
    };
    report(0xff771155,0);report(0x00771155,0);report(0xffaa2244,0);
    report(0xff771155,0);report(0xffaa2244,0);
    assert(rotation.repeat==1 && rotation.alternating==2 && rotation.checked==5);
    report(0xff771155,1);report(0xffaa2244,1);report(0xff771155,2);
    assert(rotation.alternating==2 && rotation.checked==6 && rotation.snapshots==8);
    rotation.note(nullptr,0,0,1116,2480,2,false);
    rotation.note(reinterpret_cast<uint8_t*>(pixels.data()),16,4464,1116,2480,2,false);
    assert(rotation.checked==6 && !rotation.depth);
    puts("PASS reference K80 drag epochs, P50/P95/P99, overflow, torn samples, wrap, RGB alternation, alpha-only changes, untrusted panel extent");
}
