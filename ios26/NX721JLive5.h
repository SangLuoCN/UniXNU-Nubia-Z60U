// SPDX-License-Identifier: BSD-2-Clause-Patent
#pragma once
#include <stdint.h>
#include <string.h>

// Multiple producers, one consumer. Never sleep or spin in a filesystem,
// display or IRQ callback. Ring overflow and contention are observable.
namespace NxLive5 {
constexpr unsigned Slots=4096, MaxBatch=94, End=1, Hello=2;
struct Header {
    char magic[8];
    uint8_t trial[16];
    uint32_t frame, first, count, lost;
    uint64_t us;
    uint32_t flags, retainedLost, pending, checksum;
};
static_assert(sizeof(Header)==64 && sizeof(NxTrace::Event)==32);
struct Stream {
    NxTrace::Event ring[Slots];
    unsigned gate, start, end, lost, sent, finished;
    uint64_t heartbeat;
    bool take() {
        unsigned clear=0;
        return __atomic_compare_exchange_n(&gate,&clear,1u,false,__ATOMIC_ACQUIRE,__ATOMIC_RELAXED);
    }
    void release() { __atomic_store_n(&gate,0u,__ATOMIC_RELEASE); }
    void push(NxTrace::Event e) {
        if (__atomic_load_n(&finished,__ATOMIC_RELAXED)) return;
        if (!take()) { __atomic_fetch_add(&lost,1u,__ATOMIC_RELAXED); return; }
        if (end-start==Slots) {
            ++start;
            __atomic_fetch_add(&lost,1u,__ATOMIC_RELAXED);
        }
        ring[end++%Slots]=e;
        release();
    }
    unsigned next(char *out,unsigned cap,unsigned frame,uint64_t now,const uint8_t *trial,
                  unsigned retainedLoss,bool closing) {
        if (!out || cap<sizeof(Header)+MaxBatch*sizeof(NxTrace::Event)) return 0;
        if (__atomic_load_n(&finished,__ATOMIC_ACQUIRE)) return UINT32_MAX;
        Header h{};
        memcpy(h.magic,"NXLIVE05",8);
        memcpy(h.trial,trial,16);
        h.frame=frame; h.us=now; h.retainedLost=retainedLoss;
        if (!frame) h.flags=Hello;
        else {
            if (!take()) return UINT32_MAX;
            const unsigned avail=end-start;
            if (!closing && !avail && now<heartbeat) {release();return UINT32_MAX;}
            h.first=sent; h.count=avail>MaxBatch?MaxBatch:avail;
            h.pending=avail-h.count;
            const unsigned i=start%Slots;
            const unsigned part=(Slots-i<h.count)?Slots-i:h.count;
            memcpy(out+sizeof(h),ring+i,part*32);
            if(part<h.count)memcpy(out+sizeof(h)+part*32,ring,(h.count-part)*32);
            start+=h.count;sent+=h.count;
            if (closing && !h.pending) {
                h.flags=End; __atomic_store_n(&finished,1u,__ATOMIC_RELEASE);
            }
            release();
        }
        heartbeat=now+5000000;
        h.lost=__atomic_load_n(&lost,__ATOMIC_RELAXED);
        memcpy(out,&h,sizeof(h));
        const unsigned len=sizeof(h)+h.count*32;
        h.checksum=NxTrace::crc(reinterpret_cast<const uint8_t *>(out),len);
        memcpy(out,&h,sizeof(h));
        return len;
    }
};
}
