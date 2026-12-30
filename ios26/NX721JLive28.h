// SPDX-License-Identifier: BSD-2-Clause-Patent
#pragma once
#include <stdint.h>
#include <string.h>
#define NX_LIVE_MPSC28 1
// The retained writer already publishes separate slots with release/acquire.
// Use that ownership rule here too, without holding a producer gate while USB
// copies an entire batch. Callback admission is bounded to 16 atomic attempts.
// Saturation and excessive producer contention remain explicit losses.
namespace NxLive5 {
constexpr unsigned Slots=8192,MaxBatch=94,End=1,Hello=2;
struct Header {
    char magic[8];uint8_t trial[16];
    uint32_t frame,first,count,lost;uint64_t us;
    uint32_t flags,retainedLost,pending,checksum;
};
static_assert(sizeof(Header)==64 && sizeof(NxTrace::Event)==32);
struct Stream {
    static constexpr uint64_t Closed=1ULL<<63;
    NxTrace::Event ring[Slots]{};
    unsigned ready[Slots]{},start=0,lost=0,sent=0,finished=0;
    uint64_t claimed=0,heartbeat=0;
    unsigned written()const{return uint32_t(__atomic_load_n(&claimed,__ATOMIC_ACQUIRE));}
    unsigned pending()const{return written()-__atomic_load_n(&start,__ATOMIC_ACQUIRE);}
    void push(NxTrace::Event e) {
        uint64_t tail=__atomic_load_n(&claimed,__ATOMIC_RELAXED);
        for(unsigned tries=0;tries<16;tries++){
            if(tail&Closed)return;
            if(uint32_t(tail)-__atomic_load_n(&start,__ATOMIC_ACQUIRE)>=Slots){
                __atomic_fetch_add(&lost,1u,__ATOMIC_RELAXED);return;
            }
            // 32-bit sequence wraps without touching the closed flag.
            const uint64_t next=uint32_t(tail+1);
            if(!__atomic_compare_exchange_n(&claimed,&tail,next,false,__ATOMIC_ACQ_REL,__ATOMIC_RELAXED))continue;
            const unsigned slot=uint32_t(tail)%Slots;
            ring[slot]=e;
            __atomic_store_n(ready+slot,1u,__ATOMIC_RELEASE);
            return;
        }
        __atomic_fetch_add(&lost,1u,__ATOMIC_RELAXED);
    }
    unsigned next(char *out,unsigned cap,unsigned frame,uint64_t now,const uint8_t *trial,
                  unsigned retainedLoss,bool closing) {
        if(!out || cap<sizeof(Header)+MaxBatch*sizeof(NxTrace::Event))return 0;
        if(__atomic_load_n(&finished,__ATOMIC_ACQUIRE))return UINT32_MAX;
        Header h{};memcpy(h.magic,"NXLIVE05",8);memcpy(h.trial,trial,16);
        h.frame=frame;h.us=now;h.retainedLost=retainedLoss;
        if(!frame)h.flags=Hello;
        else{
            if(closing)__atomic_fetch_or(&claimed,Closed,__ATOMIC_ACQ_REL);
            const uint64_t cursor=__atomic_load_n(&claimed,__ATOMIC_ACQUIRE);
            const unsigned first=__atomic_load_n(&start,__ATOMIC_RELAXED);
            const unsigned available=uint32_t(cursor)-first;
            if(!available && !(cursor&Closed) && now<heartbeat)return UINT32_MAX;
            h.first=sent;
            while(h.count<MaxBatch && h.count<available){
                const unsigned slot=(first+h.count)%Slots;
                if(!__atomic_load_n(ready+slot,__ATOMIC_ACQUIRE))break;
                memcpy(out+sizeof(h)+h.count*sizeof(NxTrace::Event),ring+slot,sizeof(NxTrace::Event));
                __atomic_store_n(ready+slot,0u,__ATOMIC_RELEASE);
                ++h.count;
            }
            // Preserve a reserved but unpublished slot. Never skip a stalled
            // producer or close the stream while it still owns a record.
            h.pending=available-h.count;
            if(!h.count && h.pending)return UINT32_MAX;
            __atomic_store_n(&start,first+h.count,__ATOMIC_RELEASE);
            sent+=h.count;
            if((cursor&Closed) && !h.pending){
                h.flags=End;__atomic_store_n(&finished,1u,__ATOMIC_RELEASE);
            }
        }
        heartbeat=now+5000000;h.lost=__atomic_load_n(&lost,__ATOMIC_RELAXED);
        memcpy(out,&h,sizeof(h));const unsigned bytes=sizeof(h)+h.count*sizeof(NxTrace::Event);
        h.checksum=NxTrace::crc(reinterpret_cast<const uint8_t*>(out),bytes);memcpy(out,&h,sizeof(h));
        return bytes;
    }
};
}
