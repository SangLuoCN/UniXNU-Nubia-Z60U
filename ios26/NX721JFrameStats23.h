// SPDX-License-Identifier: BSD-2-Clause-Patent
#pragma once
#include <stdint.h>
namespace NxFrameStats23 {
// One presentation writer. The 8x8 probes follow the K80 visible RGB
// signature grid. Only aggregate counts can leave the kernel.
struct Rotation {
    uint32_t previous[64]{},older[64]{},depth=0,epoch=0;
    uint32_t checked=0,repeat=0,alternating=0,snapshots=0;
    void note(const uint8_t *p,uint64_t size,unsigned pitch,unsigned width,unsigned height,
              unsigned contact,bool staged) {
        if(staged)__atomic_fetch_add(&snapshots,1u,__ATOMIC_RELAXED);
        if(!p || (uintptr_t(p)&3) || width!=1116 || height!=2480 || pitch!=4464 ||
           size!=uint64_t(pitch)*height || (contact&1u)){depth=0;return;}
        if(epoch!=contact){epoch=contact;depth=0;}
        unsigned changed=0,cycled=0;
        const auto *pixels=reinterpret_cast<const volatile uint32_t *>(p);
        for(unsigned i=0;i<64;i++){
            const unsigned y=(2*(i/8)+1)*height/16, x=(2*(i%8)+1)*width/16;
            const unsigned rgb=pixels[y*(pitch/4)+x]&0xffffff;
            changed+=(rgb!=previous[i]);cycled+=(rgb==older[i] && rgb!=previous[i]);
            older[i]=previous[i];previous[i]=rgb;
        }
        __atomic_fetch_add(&checked,1u,__ATOMIC_RELAXED);
        if(depth && !changed)__atomic_fetch_add(&repeat,1u,__ATOMIC_RELAXED);
        // Ignore isolated changes to the cursor, clock and other small areas.
        if(depth==2 && cycled>=16 && cycled*4>=changed*3)
            __atomic_fetch_add(&alternating,1u,__ATOMIC_RELAXED);
        if(depth<2)++depth;
    }
};
// Non-consuming reader of the reference ZornDragTiming26 sequence ring.
// Do not combine finger-up idle time and motion. Discard an incomplete
// window and report the overrun instead of publishing biased percentiles.
template<class Ring> struct Drag {
    uint32_t cursor=0,values[Ring::Capacity]{};
    unsigned percentile(unsigned n,unsigned pct)const {
        if(!n)return 0;
        unsigned rank=(n*pct+99)/100,result=0;
        for(uint32_t bit=1u<<31;bit;bit>>=1){
            unsigned lower=0;
            const auto threshold=result|bit;
            for(unsigned i=0;i<n;i++)lower+=values[i]<threshold;
            if(lower<rank)result=threshold;
        }
        return result;
    }
    bool snapshot(const Ring &r,uint32_t *out){
        const uint32_t end=r.mark(),start=cursor;
        cursor=end;
        const uint32_t n=end-start;
        for(unsigned i=0;i<6;i++)out[i]=0;
        if(n>Ring::Capacity){out[5]=n-Ring::Capacity;return false;}
        unsigned longest=0;
        for(unsigned i=0;i<n;i++){
            const uint32_t seq=start+i+1;
            const auto v=__atomic_load_n(&r.slots[seq%Ring::Capacity],__ATOMIC_ACQUIRE);
            if(uint32_t(v>>32)!=seq || !uint32_t(v)){out[5]++;continue;}
            values[i]=uint32_t(v);
            if(longest<values[i])longest=values[i];
        }
        if(out[5])return false;
        out[0]=n;out[1]=percentile(n,50);out[2]=percentile(n,95);
        out[3]=percentile(n,99);out[4]=longest;
        return true;
    }
};
}
