#include <cassert>
#include <cstdio>
#include "NX721JScanout26.h"
using namespace NxScanout26;
constexpr uint64_t length=4864*2622;
constexpr Target back{0x90000000,4864};
static Buffer frame(unsigned i,uint32_t producer=1) {
    return {i+1,1,length,producer,{0x10000000u+i*0x2000000u,4864}};
}
struct Port {
    uint64_t now=0;uint32_t scan=4;
    bool ready=true,valid=true,armed=false,fault=false,busy=false,seeded=false,advance=false;
    Target showing=back;
    bool lease(){return ready;}
    bool binding(const Buffer &){return valid;}
    uint64_t nowUs(){return now;}
    void program(Target target){armed=true;showing=target;}
    bool sample(ZornDpuLatch26::Sample &s){
        if(advance && armed)++scan;
        s={scan,showing.address,showing.address,showing.stride,showing.stride,busy,fault};return true;
    }
    void pause(){now+=100;}
    bool seed(const Buffer &src,Target dst){
        seeded=true;return src.target.address==showing.address && dst.address==back.address;
    }
};
int main(){
    Queue q;
    Port port;
    assert(!q.begin({back.address,4464},length));
    assert(q.begin(back,length));
    for(unsigned n=0;n<1200;++n){
        const auto i=n%3;
        auto b=frame(i,n+2);
        b.generation=1+n/3;
        assert(q.retain(i,b));
        assert(!q.retain((n+1)%3,b));
        assert(q.submit(port,i,b.generation-1,1)==Outcome::Ineligible);
        assert(q.submit(port,i,b.generation,b.producer-1)==Outcome::Retry);
        port.armed=false;
        assert(q.submit(port,i,b.generation,b.producer)==Outcome::Retry && port.armed);
        assert(q.slots[i].state==Queue::Pending);
        if(n)assert(q.slots[(n-1)%3].state==Queue::Scanning);
        ++port.scan;
        assert(q.settle(port)==Outcome::Latched);
        assert(q.slots[i].state==Queue::Scanning);
        if(n)assert(q.slots[(n-1)%3].state==Queue::Free);
    }
    port.armed=false;port.advance=true;
    assert(q.revert(port)==Outcome::Latched && port.seeded && port.showing.address==back.address);
    assert(q.submitted==1200 && q.latched==1200 && q.reverted==1);
    for(unsigned n=0;n<6;++n){
        Queue t;Port p;
        assert(t.begin(back,length));
        assert(t.retain(0,frame(0,0xffffffffu)));
        assert(t.submit(p,0,1,1)==Outcome::Retry);
        ++p.scan;
        if(n==0)p.now=50001;
        if(n==1)p.ready=false;
        if(n==2)p.valid=false;
        if(n==3)p.fault=true;
        if(n==4)p.showing.stride=4464;
        if(n==5)p.scan+=6;
        assert(t.settle(p)==Outcome::Frozen);
        assert(t.slots[0].state==Queue::Pending);
        assert(!t.retain(1,frame(1)));
        assert(t.revert(p)==Outcome::Frozen);
    }
    // The initial poll saw both pipes clear. A foreign flush or a
    // changed route before the boundary must freeze with the slot held.
    for(unsigned n=0;n<3;++n){
        Queue t;Port p;
        assert(t.begin(back,length) && t.retain(0,frame(0)));
        assert(t.submit(p,0,1,1)==Outcome::Retry);
        if(n==0)p.busy=true;
        if(n==1)p.showing.address+=4096;
        if(n==2)p.showing.stride+=64;
        assert(t.settle(p)==Outcome::Frozen && t.slots[0].state==Queue::Pending);
    }
    Queue rollover;Port last;last.scan=0xffffffffu;
    assert(rollover.begin(back,length) && rollover.retain(0,frame(0)));
    assert(rollover.submit(last,0,1,1)==Outcome::Retry);
    ++last.scan;
    assert(rollover.settle(last)==Outcome::Latched);
    puts("PASS simulated 1200 triple-buffer flips, generation, fence wrap, pending holds, fallback and 9 fault modes plus scan rollover");
}
