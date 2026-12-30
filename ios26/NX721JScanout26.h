// SPDX-License-Identifier: BSD-2-Clause-Patent
#pragma once
#include "NX721JQseed26.h"
#include "ZornDpuLatch26.h"
#include "ZornDpuPages26.h"
// Under the framebuffer writer lock. The owner supplies already leased,
// authenticated surface mappings. This class never owns a raw device address.
namespace NxScanout26 {
using Target=ZornDpuLatch26::Target;
using Result=ZornDpuLatch26::Result;
enum class Outcome { Latched, Retry, Ineligible, Frozen };
struct Buffer {
    uint64_t identity;             // stable owner identity, not a pointer
    uint64_t generation;
    uint64_t mappedBytes;
    uint32_t producer;
    Target target;
    bool qualified()const {
        const auto &t=target;
        return identity && generation && producer && t.address && !(t.address&3) &&
            NxQseed26::Layout{t.stride,mappedBytes}.valid() &&
            mappedBytes<=(uint64_t(1)<<32)-t.address;
    }
    bool conflicts(const Buffer &b)const {
        return identity==b.identity ||
            (target.address<b.target.address+b.mappedBytes && b.target.address<target.address+mappedBytes);
    }
};
struct Queue {
    enum State : unsigned {Free, Rendering, Pending, Scanning};
    struct Slot { State state=Free; Buffer buffer{}; };
    Slot slots[3]{};
    int current=-1, pending=-1;
    Target fallback{};
    bool frozen=false,started=false;
    uint32_t initialScan=0,priorScan=0;
    bool observedClear=false;
    uint64_t armedAt=0,submitted=0,latched=0,reverted=0,waited=0;
    bool begin(Target back,uint64_t available){
        if(started || frozen || !back.address || (back.address&3) ||
           !NxQseed26::Layout{back.stride,available}.valid() ||
           available>(uint64_t(1)<<32)-back.address)return false;
        fallback=back;started=true;return true;
    }
    bool retain(unsigned index,const Buffer &buffer){
        if(!started || frozen || index>=3 || slots[index].state!=Free || !buffer.qualified())return false;
        const uint64_t fallbackBytes=uint64_t(fallback.stride)*NxQseed26::Height;
        if(buffer.target.address<fallback.address+fallbackBytes &&
           fallback.address<buffer.target.address+buffer.mappedBytes)return false;
        for(const auto &s:slots)if(s.state!=Free && buffer.conflicts(s.buffer))return false;
        slots[index]={Rendering,buffer};return true;
    }
    Target shown() const {return current<0?fallback:slots[current].buffer.target;}
    // arm() samples both pipes and flush before programming. A busy request
    // has not changed any slot. A fault/route change invalidates ownership.
    template<class Port>
    Outcome submit(Port &port,unsigned i,uint64_t generation,uint32_t completed){
        if(frozen)return Outcome::Frozen;
        if(i>=3 || slots[i].state!=Rendering || slots[i].buffer.generation!=generation)
            return Outcome::Ineligible;
        const auto &b=slots[i].buffer;
        if(pending>=0 || !completed || uint32_t(completed-b.producer)>=0x80000000u)return Outcome::Retry;
        if(!port.lease() || !port.binding(b))return stop();
        armedAt=port.nowUs();
        const auto rc=ZornDpuLatch26::arm(port,shown(),b.target,initialScan);
        if(rc==Result::Pending)return Outcome::Retry;
        if(rc!=Result::Confirmed)return stop();
        priorScan=initialScan;observedClear=false;
        pending=int(i);slots[i].state=Pending;++submitted;
        return settle(port);
    }
    template<class Port>
    Outcome settle(Port &port){
        if(frozen)return Outcome::Frozen;
        if(pending<0)return Outcome::Ineligible;
        auto &next=slots[pending];
        if(!port.lease() || !port.binding(next.buffer) || port.nowUs()-armedAt>=50000)return stop();
        ZornDpuLatch26::Sample s{};
        if(!port.sample(s) || s.fault || uint32_t(s.scan-initialScan)>6 || port.nowUs()-armedAt>=50000)
            return stop();
        // Mirror K80 transfer() across nonblocking settle calls. Once clear,
        // a second pending flush cannot be attributed to the original flip.
        if(uint32_t(s.scan-priorScan)>6 || !port.lease())return stop();
        priorScan=s.scan;
        if(s.pending){
            if(observedClear)return stop();
            ++waited;return Outcome::Retry;
        }
        if(!s.matches(next.buffer.target))return stop();
        observedClear=true;
        if(s.scan==initialScan){++waited;return Outcome::Retry;}
        if(!port.binding(next.buffer))return stop();
        if(current>=0)slots[current].state=Free;
        current=pending;pending=-1;next.state=Scanning;++latched;
        return Outcome::Latched;
    }
    template<class Port>
    Outcome revert(Port &port){
        if(frozen)return Outcome::Frozen;
        if(pending>=0)return Outcome::Retry;
        if(current<0)return Outcome::Ineligible;
        // Reconstruct the logical fallback first. Never present stale memory.
        if(!port.lease() || !port.binding(slots[current].buffer) ||
           !port.seed(slots[current].buffer,fallback) || !port.lease())return stop();
        const auto rc=ZornDpuLatch26::transfer(port,shown(),fallback);
        if(rc==Result::Pending && !port.armed)return Outcome::Retry;
        if(rc!=Result::Confirmed || !port.lease())return stop();
        slots[current].state=Free;current=-1;++reverted;
        return Outcome::Latched;
    }
    Outcome stop(){frozen=true;return Outcome::Frozen;}
};
}
