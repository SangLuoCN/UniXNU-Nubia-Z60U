// SPDX-License-Identifier: BSD-2-Clause-Patent
#include <cassert>
#include <cstdio>
#include <thread>
#include <atomic>
#include <vector>
#include "NX721JTrace26.h"
#include "NX721JLive28.h"
static NxLive5::Stream stream,overflow,stalled,wrap;
static uint8_t trial[16];alignas(NxLive5::Header) static char data[3072];
int main(){
    using Q=NxLive5::Stream;using H=NxLive5::Header;
    unsigned frame=0,seen=0;std::atomic<unsigned> done{0};
    std::thread threads[4];
    for(unsigned p=0;p<4;p++)threads[p]=std::thread([&,p]{
        for(unsigned i=0;i<10000;i++)stream.push({i,0x225,0,p,i^0xa5a5u});
        ++done;
    });
    unsigned perProducer[4]{};
    while(done.load()!=4 || stream.pending()){
        const unsigned n=stream.next(data,sizeof(data),frame,100,trial,0,false);
        if(n==UINT32_MAX)continue;assert(n && n<=3072);++frame;
        H h;memcpy(&h,data,sizeof(h));assert(h.count<=94);
        for(unsigned i=0;i<h.count;i++){
            NxTrace::Event e;memcpy(&e,data+64+i*32,32);
            assert(e.a<4 && e.b==(e.timeUs^0xa5a5u));
            assert(e.timeUs>=perProducer[e.a]);perProducer[e.a]=unsigned(e.timeUs)+1;++seen;
        }
    }
    for(auto &t:threads)t.join();
    assert(seen+stream.lost==40000);
    auto n=stream.next(data,sizeof(data),frame,101,trial,0,true);
    assert(n>=64 && (reinterpret_cast<H*>(data)->flags&NxLive5::End));
    auto before=stream.written();stream.push({});assert(stream.written()==before);
    for(unsigned i=0;i<NxLive5::Slots+7;i++)overflow.push({i,0,0,i,i});
    assert(overflow.lost==7 && overflow.pending()==NxLive5::Slots);
    // A preempted producer owns slot 0. Closing must wait for publication.
    stalled.claimed=1;stalled.push({2,0,0,0,0});
    assert(stalled.next(data,sizeof(data),1,100,trial,0,true)==UINT32_MAX);
    assert(!stalled.finished);
    stalled.ring[0]={1,0,0,0,0};__atomic_store_n(&stalled.ready[0],1u,__ATOMIC_RELEASE);
    assert(stalled.next(data,sizeof(data),1,101,trial,0,true)==128);
    assert(reinterpret_cast<H*>(data)->count==2 && stalled.finished);
    wrap.claimed=UINT32_MAX-2;wrap.start=UINT32_MAX-2;
    for(unsigned i=0;i<5;i++)wrap.push({i,0,0,0,0});
    assert(wrap.pending()==5 && wrap.written()==2);
    assert(wrap.next(data,sizeof(data),1,100,trial,0,true)==224 && wrap.finished);
    puts("PASS live MPSC ownership, concurrent producers, explicit saturation, stalled publication, closing admission and sequence wrap");
}
