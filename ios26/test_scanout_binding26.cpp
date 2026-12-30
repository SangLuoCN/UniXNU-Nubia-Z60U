#include <cassert>
#include <cstdio>
#include <cstring>
#include <cstdlib>
#include <memory>
#include <vector>
#include "NX721JScanoutBinding26.h"
using namespace NxScanout26;
constexpr uint32_t W=1206,H=2622,PixelBytes=W*4;
constexpr uint64_t attrs=(3ULL<<53)|(1ULL<<10)|(3ULL<<6)|3ULL;
struct Memory {uint64_t length;uint64_t getLength()const{return length;}};
struct TestSurface {
    struct Shared {bool tiled=false;} state;
    struct Info {
        uint32_t pixelFormat=0x42475241,bytesPerElement=4,planeCount=0,elementWidth=1,elementHeight=1;
        uint32_t prohibitUseCount=0,protectionOptions=0,width=W,height=H,bytesPerRow=0,offset=0,allocSize=0;
    } info;
    Memory *memory=nullptr;
    uint8_t *kbase=nullptr,*kpixels=nullptr;
    bool client=false;uint32_t sid=23;
    uint8_t *pixels(){return kpixels+info.offset;}
    Shared *shared(){return &state;}
};
struct Slot {
    TestSurface *surface;Memory *mem;unsigned sid;
    uint64_t mapStart,mapBytes;uint32_t iova;uint64_t generation,identity;
};
struct Port {
    Target shown;bool held=true,busy=false,fault=false;
    bool lease()const{return held;}
    bool sample(ZornDpuLatch26::Sample &s)const{
        s={88,shown.address,shown.address,shown.stride,shown.stride,busy,fault};return true;
    }
};
using Bytes=std::unique_ptr<uint8_t,decltype(&free)>;
Bytes aligned(size_t size){
    void *p=nullptr;assert(!posix_memalign(&p,KernelPage,size));return Bytes(static_cast<uint8_t*>(p),free);
}
void run(unsigned pitch,unsigned offset){
    const uint64_t size=(KernelPage+offset+uint64_t(pitch)*H+KernelPage-1)&~uint64_t(KernelPage-1);
    auto data=aligned(size),back=aligned(BackSize);
    memset(back.get(),0xd7,BackSize);memset(data.get(),0,size);
    Memory mem{size};TestSurface s{};
    s.memory=&mem;s.kbase=data.get();s.kpixels=data.get()+KernelPage;
    s.info.bytesPerRow=pitch;s.info.offset=offset;s.info.allocSize=uint32_t(size-KernelPage);
    const int32_t full[]={0,0,W,H},partial[]={0,0,W-1,H};
    Region region{};
    auto eligible=[&](){return fullRegion(&s,full,full,size,region);};
    assert(!fullRegion(&s,partial,full,size,region));
    assert(!fullRegion(&s,full,partial,size,region));
    s.info.pixelFormat=0x52474241;assert(!eligible());s.info.pixelFormat=0x42475241;
    s.state.tiled=true;assert(!eligible());s.state.tiled=false;
    s.info.protectionOptions=1;assert(!eligible());s.info.protectionOptions=0;
    assert(!fullRegion(&s,full,full,size-1,region));assert(eligible());
    Slot slot{&s,&mem,s.sid,region.start,region.bytes,0x10000000,77,999};
    Buffer frame{slot.identity,slot.generation,region.bytes-region.bias,7,{slot.iova+region.bias,pitch}};
    Port port{frame.target};
    auto physical=[&](uintptr_t v)->uint64_t{
        const uint64_t src=v-uintptr_t(data.get()),dst=v-uintptr_t(back.get());
        if(src<size)return 0x8c0000000ULL+src;
        assert(dst<BackSize);return BackAddress+dst;
    };
    std::vector<uint64_t> leaves(region.bytes/DpuPage);
    for(size_t i=0;i<leaves.size();i++)leaves[i]=physical(uintptr_t(s.kbase)+region.start+i*DpuPage)|attrs;
    unsigned copies=0,barriers=0;
    auto restore=[&](){return restoreLogical(port,slot,frame,leaves.data(),unsigned(leaves.size()),attrs,
        back.get(),BackSize,physical,
        [&](const uint8_t *src,uint32_t *dst,uint32_t w){assert(w==W);++copies;memcpy(dst,src,w*4);},
        [&]{++barriers;});};
    ++slot.generation;assert(!restore());--slot.generation;
    ++s.sid;assert(!restore());--s.sid;
    port.busy=true;assert(!restore());port.busy=false;
    port.fault=true;assert(!restore());port.fault=false;
    port.held=false;assert(!restore());port.held=true;
    for(unsigned i:{0u,unsigned(leaves.size()/2),unsigned(leaves.size()-1)}){
        leaves[i]^=0x1000;assert(!restore());leaves[i]^=0x1000;
    }
    assert(!copies && !barriers);
    for(unsigned y=0;y<H;y++)for(unsigned x=0;x<W;x++)
        reinterpret_cast<uint32_t*>(s.pixels()+y*pitch)[x]=0xff000000u|(y<<12)|x;
    assert(restore() && copies==H && barriers==1);
    for(unsigned y=0;y<H;y++){
        assert(!memcmp(back.get()+y*BackStride,s.pixels()+y*pitch,PixelBytes));
        for(unsigned i=PixelBytes;i<BackStride;i++)assert(back.get()[y*BackStride+i]==0xd7);
    }
    for(uint64_t i=BackStride*H;i<BackSize;i++)assert(back.get()[i]==0xd7);
}
int main(){
    run(PixelBytes,0);run(4864,4);run(5120,4092);run(4864,KernelPage+4);
    puts("PASS K80 restore on 4 NX logical surfaces: 1206x2622, 4K boundary, 16K offset, stride padding, old binding, mismatched leaves, pending and fault");
}
