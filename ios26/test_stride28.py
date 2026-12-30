"""Exercise the generated NX QSEED transaction, register guard and real CTL/DSI protocol."""
from pathlib import Path
import subprocess,sys
s=Path(sys.argv[1]).read_text();out=Path(sys.argv[2])
a=s.index('    bool writeDpuForScale(');b=s.index('\n    bool readDsi(',a);guard=s[a:b]
a=s.index('bool buildQseedK80478(');b=s.index('template<class Port>',a);builder=s[a:b]
a=s.index('                        struct QTransition');b=s.index('                        uint32_t xfer[C::Words]{};',a);transaction=s[a:b]
code=r"""
#include <cassert>
#include <cstdint>
#include <map>
#include <vector>
#include <cstdio>
#include "ZornQseedRoundTrip.h"
#include "ZornDpuCommandTransfer339.h"
namespace Q=ZornQseedRoundTrip;namespace C=ZornDpuCommandTransfer339;
namespace V=ZornVigMediaGeometry;
struct Guard {
    struct Range {uint64_t base,bytes;};
    static constexpr unsigned kVigSourcePage=8;
    std::map<uint32_t,uint32_t> r;
    std::vector<uint32_t> writes;
    bool bufferSwitch_=true,manual_=true,failSecondPitch=false,wrongReadback=false;
    bool read(unsigned index,Range range,uint32_t at,uint32_t &value) {
        assert(index==kVigSourcePage && range.base==ZornDpuHandoff321::Mdp+0x4000 && range.bytes==0x4000);
        value=r[0x4000+at];return true;
    }
    bool storeWord(unsigned index,uint32_t at,uint32_t value) {
        assert(index==kVigSourcePage);
        unsigned offset=0x4000+at;
        if(failSecondPitch && offset==0x7024)return false;
        r[offset]=wrongReadback && offset==0x7024?4464:value;writes.push_back(offset);return true;
    }
"""+guard+r"""
};
struct Port {
    Guard guard;uint64_t clock=0;unsigned frames=0,kicks=0,acks=0;
    bool done=false,held=true;void *scaleContext=nullptr;bool (*programScale)(void*)=nullptr;
    Port(){
        guard.r[C::Vig0Source]=guard.r[C::Vig1Source]=ZORN_SCANOUT_FRONT;
        guard.r[C::Vig0Stride]=guard.r[C::Vig1Stride]=4464;
    }
    uint64_t nowUs(){return ++clock;}
    void delayMs(unsigned ms){clock+=ms*1000;}
    bool lease(){return held;}
    bool readMdp(uint32_t offset,uint32_t &value){
        value=guard.r[offset];
        switch(offset){
        case 0:value=0xa0000000;break;
        case C::CtlTop:value=1u<<17;break;
        case C::CtlIntfActive:value=2;break;
        case C::CtlFetchActive:value=0x30000;break;
        case C::CtlFlush:case C::CtlStart:case C::Interrupt2Enable:value=0;break;
        case C::Interrupt2Status:value=done?1:0;break;
        }return held;
    }
    bool writeScale(uint32_t offset,uint32_t value){return lease() && guard.writeDpuForScale(offset,value);}
    bool writeMdp(uint32_t offset,uint32_t value){
        if(!lease())return false;
        if(offset==C::Vig0Source && programScale && !programScale(scaleContext))return false;
        if(offset==C::CtlFlush){
            assert(guard.r[C::Vig0Source]==guard.r[C::Vig1Source]);
            assert(guard.r[C::Vig0Stride]==guard.r[C::Vig1Stride]);
        }
        guard.r[offset]=value;guard.writes.push_back(offset);
        if(offset==C::CtlStart){++kicks;++frames;done=true;}
        if(offset==C::Interrupt2Clear){done=false;++acks;}
        return true;
    }
    bool readIntf(uint32_t offset,uint32_t &value){
        value=offset==C::AutoRefreshConfig?60:offset==C::InterfaceFrames?frames:0;return held;
    }
    bool readDsi(uint32_t offset,uint32_t &value){
        value=offset==0?0x20080000:offset==4?0x1f5:offset==0xa8?0x1f1f:
            offset==C::DsiInterrupt && done?C::DsiDone:0;
        return held;
    }
    bool writeDsi(uint32_t offset,uint32_t value){return offset==C::DsiInterrupt && value==C::DsiDone;}
};
"""+builder+r"""
ZornQseedScanout::Configuration plan(){
    uint32_t geo[V::Words]{};geo[0]=V::Observed;
    for(unsigned p=0;p<2;p++){
        auto *r=geo+1+p*V::PipeWords;
        r[V::SourceSize]=r[V::DestinationSize]=ZornQseedScanout::pair(558,2480);
        r[V::SourceOrigin]=r[V::DestinationOrigin]=p*558;
        r[V::Address]=ZORN_SCANOUT_FRONT;r[V::Stride]=4464;
        r[V::Format]=0x237ff;r[V::Unpack]=0x03020001;r[V::Operation]=0x80000000;r[V::ScalerVersion]=0x3003;
    }
    ZornQseedScanout::Configuration result{};assert(buildQseedK80478(geo,ZORN_SCANOUT_BYTES,result));return result;
}
void apply(Port &port,const Q::Configuration &from,const Q::Configuration &to,
           uint32_t source,uint32_t target,uint32_t pitch,uint32_t (&result)[C::Words]){
    const auto &origQseed=from,&scaledQseed=to;
"""+transaction+r"""
    C::run(port,source,pitch,result,{target,60});
    port.programScale=nullptr;port.scaleContext=nullptr;
}
int main(){
    Port p;const auto scaled=plan();Q::Configuration original{};
    assert(Q::snapshot(p,scaled,original) && Q::matches(p,original));
    uint32_t r[C::Words]{};
    apply(p,original,scaled,ZORN_SCANOUT_FRONT,ZORN_SCANOUT_BACK,4464,r);
    assert(r[C::Status]==C::TransferObserved && !r[C::Retain] && p.kicks==1 && Q::matches(p,scaled));
    assert(p.guard.r[C::Vig0Stride]==4864 && p.guard.r[C::Vig1Stride]==4864);
    assert(p.guard.writes[2]==C::Vig0Stride && p.guard.writes[27]==C::Vig1Stride);
    // Active managed direct surfaces may have their own valid pitch. Only
    // the geometry owner may skip pitch; transaction checks remain strict.
    p.guard.r[C::Vig0Stride]=p.guard.r[C::Vig1Stride]=5120;
    assert(!Q::matches(p,scaled) && Q::matches(p,scaled,true));
    p.guard.r[C::Vig0Stride]=p.guard.r[C::Vig1Stride]=4864;
    apply(p,scaled,original,ZORN_SCANOUT_BACK,ZORN_SCANOUT_FRONT,4864,r);
    assert(r[C::Status]==C::TransferObserved && !r[C::Retain] && p.kicks==2 && Q::matches(p,original));
    assert(p.guard.r[C::Vig0Stride]==4464 && p.guard.r[C::Vig1Stride]==4464);
    for(unsigned fail=0;fail<2;fail++){
        Port bad;Q::Configuration saved{};assert(Q::snapshot(bad,scaled,saved));
        bad.guard.failSecondPitch=fail==0;bad.guard.wrongReadback=fail==1;
        apply(bad,saved,scaled,ZORN_SCANOUT_FRONT,ZORN_SCANOUT_BACK,4464,r);
        assert(r[C::Status]==C::ProgramUncertain && r[C::Retain] && !bad.kicks);
        for(auto offset:bad.guard.writes)assert(offset!=C::CtlFlush && offset!=C::CtlStart);
    }
    assert(!p.guard.writeDpuForScale(0x5024,5120));
    assert(!p.guard.writeDpuForScale(0x6024,4864));
    p.guard.manual_=false;assert(!p.guard.writeDpuForScale(0x5024,4864));
    Port bad;bad.guard.r[C::Vig0Stride]=5120;
    apply(bad,original,scaled,ZORN_SCANOUT_FRONT,ZORN_SCANOUT_BACK,4464,r);
    assert(r[C::Status]==C::WrongTopology && !bad.kicks && bad.guard.writes.empty());
    puts("PASS actual NX QSEED build, register whitelist and CTL/DSI transaction: 4464->4864->4464, both-pipe readback, dynamic direct pitch, partial write retention, wrong readback and invalid route refusal");
}
"""
out.write_text(code)
root=Path.cwd();headers=Path(sys.argv[3]).resolve()
subprocess.run(['xcrun','clang++','-std=c++17','-O1','-fsanitize=address,undefined','-fno-sanitize-recover=all',
 '-ivfsoverlay',headers/'headers.vfs.json','-iquote',headers,
 '-iquote',root/'.local-build/nx26/kernel/nx-board-include',
 '-iquote',root/'references/UniXNU-zorn/patches/gpu/ios26-perf-dvfs',out,'-o',out.with_suffix('')],check=True)
subprocess.run([out.with_suffix('')],check=True)
