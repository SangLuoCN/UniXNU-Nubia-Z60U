// SPDX-License-Identifier: BSD-2-Clause-Patent
#pragma once
#include "NX721JScanout26.h"
#include "ZornDpuRestore26.h"

namespace NxScanout26 {
// K80's retained binding checks adapted to the NX logical canvas. Callers
// must hold the surface and the writer lock through restore and latching.
constexpr uint32_t KernelPage=16384, DpuPage=4096, SlotBytes=32u<<20;
constexpr uint32_t SplashStart=0xe3940000u, SplashEnd=0xe6440000u;
constexpr uint32_t BackAddress=0xe4940000u, BackStride=4864;
constexpr uint64_t BackSize=(uint64_t(BackStride)*NxQseed26::Height+KernelPage-1)&~uint64_t(KernelPage-1);
static_assert(BackSize==12763136 && BackAddress+BackSize<=SplashEnd);
static_assert(NxQseed26::PanelPitch*NxQseed26::PanelHeight<=BackAddress-SplashStart);
static_assert(ZornDpuPages26::MaxPages*DpuPage==SlotBytes);

struct Region {
    uint64_t start,bytes;
    uint32_t bias;
};

template<class Surface>
bool fullRegion(Surface *surface,const int32_t *src,const int32_t *dst,
                uint64_t capacity,Region &out) {
    if(!ZornDpuFrame26::eligible(surface,src,dst,NxQseed26::Width,NxQseed26::Height) ||
       !surface->sid || uintptr_t(surface->kbase)%KernelPage ||
       uintptr_t(surface->kpixels)<uintptr_t(surface->kbase) ||
       uintptr_t(surface->kpixels)-uintptr_t(surface->kbase)!=KernelPage)return false;
    const auto &i=surface->info;
    if(uint64_t(i.allocSize)>UINT64_MAX-KernelPage || uint64_t(i.allocSize)+KernelPage>capacity ||
       uintptr_t(surface->kbase)>UINTPTR_MAX-capacity)return false;
    const uint64_t offset=KernelPage+uint64_t(i.offset);
    const uint32_t bias=offset&(DpuPage-1u);
    const uint64_t bytes=(bias+uint64_t(i.bytesPerRow)*i.height+DpuPage-1)&~uint64_t(DpuPage-1);
    const uint64_t begin=offset-bias;
    if(!bytes || bytes>SlotBytes || begin>capacity || bytes>capacity-begin)return false;
    out={begin,bytes,bias};return true;
}

// Bind the queue generation and the surface descriptor to the same source
// as the two active pipes. Reject a stale table entry even on a cache hit.
template<class Slot,class Translate>
bool confirmedBinding(const Slot &slot,const Buffer &shown,const uint64_t *leaves,
                      unsigned count,uint64_t attributes,Translate translate) {
    using namespace NxQseed26;
    const int32_t rect[]={0,0,int32_t(Width),int32_t(Height)};
    auto *s=slot.surface;
    Region region{};
    if(!shown.qualified() || !leaves || !slot.mem || !attributes ||
       (attributes&ZornDpuPages26::AddressMask) || !s ||
       !fullRegion(s,rect,rect,slot.mem->getLength(),region) ||
       region.bytes/DpuPage!=count || slot.mapStart!=region.start ||
       !ZornDpuRestore26::bound(slot,s,shown.target,Width,Height,KernelPage,SlotBytes) ||
       slot.iova% DpuPage || slot.mapBytes!=shown.mappedBytes+region.bias ||
       slot.generation!=shown.generation || slot.identity!=shown.identity)return false;
    const auto start=uintptr_t(s->kbase)+region.start;
    for(unsigned n=0;n<count;n++){
        const auto page=translate(start+uint64_t(n)*DpuPage);
        if(!page || (page&~ZornDpuPages26::AddressMask) ||
           (page>=SplashStart && page<SplashEnd) || leaves[n]!=(page|attributes))return false;
    }
    return true;
}

template<class Port,class Slot,class Translate,class Copy,class Barrier>
bool restoreLogical(Port &port,const Slot &slot,const Buffer &shown,
                    const uint64_t *leaves,unsigned count,uint64_t attributes,
                    uint8_t *dst,uint64_t extent,Translate translate,Copy copy,Barrier barrier) {
    if(!dst || extent!=BackSize || uintptr_t(dst)>UINTPTR_MAX-extent ||
       !port.lease() || !confirmedBinding(slot,shown,leaves,count,attributes,translate))return false;
    auto *s=slot.surface;
    const auto *src=static_cast<const uint8_t *>(s->pixels());
    if(uintptr_t(src)!=uintptr_t(s->kpixels)+s->info.offset)return false;
    return ZornDpuRestore26::restore(port,shown.target,src,dst,BackAddress,BackStride,
        NxQseed26::Width,NxQseed26::Height,KernelPage,translate,copy,barrier) && port.lease();
}
}
