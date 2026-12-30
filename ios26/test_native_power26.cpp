#include <cassert>
#include <cstdint>
#include <cstdio>
#include <array>
#include "NX721JPower12.h"
#include "ZornTsensGuard442.h"

namespace P=NxPower12;
static std::array<uint32_t,P::SmemBytes/4> words{};
static constexpr unsigned toc=P::SmemBytes-4096, part=0x4000, data=part+48;
struct Device { bool change=false; unsigned readFeature=0; };
static int read32(void* ctx,uint32_t off,uint32_t *v){
    assert(!(off&3) && off<=P::SmemBytes-4);
    auto &dev=*static_cast<Device*>(ctx);
    *v=words[off/4];
    if(off==data+176 && ++dev.readFeature>1 && dev.change)*v^=1;
    return 1;
}
int main(){
    auto set=[](unsigned off,uint32_t v){words[off/4]=v;};
    set(toc,0x434f5424);set(toc+4,1);set(toc+8,1);
    set(toc+32,part);set(toc+36,0x1000);set(toc+44,0xfffefffe);set(toc+48,64);
    set(part,0x54525024);set(part+4,0xfffefffe);set(part+8,0x1000);set(part+12,240);set(part+16,0x1000);
    set(part+32,0xa5a5|(137<<16));set(part+36,192);
    set(data,16);set(data+4,0x22d);
    Device device;
    for(uint32_t fc=0;fc<=0x100;++fc)for(uint32_t pc=0;pc<4;pc++){
        set(data+176,fc);set(data+180,pc);
        uint32_t code=~0u;
        assert(P::select(read32,&device,code)==0);
        auto k=P::bin(code);
        assert(k==unsigned(!(fc==3 || (fc==0xf1 && (pc==1||pc==2)) || (fc==0xf2 && pc==1))));
        const auto &cfg=P::profile[k];
        assert(cfg.initial+1==cfg.count && cfg.count==(k?5:12));
        assert(cfg.hz==(k?320000000:231000000) && cfg.bus==(k?4:1));
    }
    uint32_t code=~0u;
    set(data+176,3);Device changed{true,0};
    assert(P::select(read32,&changed,code)==HoujiSmemChanged);
    for(auto off:{toc,toc+4,toc+44,part,part+32,part+36,data,data+4,data+176}){
        auto saved=words[off/4];set(off,0xffffffffu);
        assert(P::select(read32,&device,code)!=0 && code==~0u);
        set(off,saved);
    }
    namespace T=ZornTsens441;namespace G=ZornTsensGuard442;
    uint64_t tick=1;
    auto temp=T::sample([](unsigned bank,unsigned off){
        assert(bank<3 && off>=T::Status(1) && off<=T::Status(14));
        return (1u<<21)|(bank==2?460u:410u);
    },[&](){return tick++;},[]{});
    assert(temp.cpu.count==19 && temp.gpu.count==8 && temp.cpu.hottest==410 && temp.gpu.hottest==460);
    G::Policy g{};
    assert(g.observe(temp,2,1000,false)==G::Stop::None);
    assert(g.observe({},1000,1500,true)==G::Stop::SensorsUnavailable);
    temp.gpu.hottest=T::StopDeciC;
    assert(g.observe(temp,1001,1600,false)==G::Stop::Hot);
    puts("PASS SMEM item 137, 1028 SKU combinations, malformed/changed snapshots, 27 TSENS sensors and stale/hot rejection");
}
