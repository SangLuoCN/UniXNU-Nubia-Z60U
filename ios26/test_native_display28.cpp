#include <cassert>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <vector>
#include <cmath>
#include "NX721JDisplayGeometry28.h"
#include "ZornLogicalScanout480.h"
#include "ZornQseedScanout.h"
namespace N=NxDisplay28;
int main(){
    static_assert(ZORN_SCANOUT_FRONT==N::Front && ZORN_SCANOUT_BACK==N::Back);
    static_assert(ZORN_SCANOUT_STRIDE==N::PhysicalPitch && NX_SCANOUT_BACK_STRIDE==N::LogicalPitch);
    static_assert(ZornLogicalScanout480::StridePixels==1216);
    std::vector<uint32_t> front(N::NativeBytes/4+4096,0x55abcdef);
    std::vector<uint32_t> logical(N::BackBytes/4+4096,0xd7d7d7d7);
    for(unsigned y=0;y<N::PanelHeight;y++)for(unsigned x=0;x<N::PanelWidth;x++)
        front[y*N::PanelWidth+x]=0xff000000u|(y<<12)|x;
    ZornLogicalScanout480::seedFromNative(reinterpret_cast<uint8_t*>(logical.data()),reinterpret_cast<const uint8_t*>(front.data()));
    for(unsigned y=0;y<N::Height;y++){
        for(unsigned x=0;x<N::Width;x++)
            assert(logical[y*1216+x]==front[N::nativeY(y)*N::PanelWidth+N::nativeX(x)]);
        for(unsigned x=N::Width;x<1216;x++)assert(logical[y*1216+x]==0xd7d7d7d7);
    }
    for(size_t i=N::LogicalBytes/4;i<logical.size();i++)assert(logical[i]==0xd7d7d7d7);
    for(unsigned axis=0;axis<2;axis++){
        const unsigned count=axis?N::PanelWidth:N::PanelHeight;
        for(unsigned pos=0;pos<count;pos++){
            const double source=(pos+0.5)*N::Height/N::PanelHeight-0.5+
                (axis?(N::Width-double(N::PanelWidth)*N::Height/N::PanelHeight)/2:0);
            const double limited=std::fmax(0,std::fmin(source,axis?N::Width-1:N::Height-1));
            assert(std::fabs(N::phase(pos,axis)/256.0-limited)<1.0/256+1e-8);
        }
    }
    std::vector<uint32_t> scalar(front.size(),0xdeadbeef),cached(front.size(),0xdeadbeef);
    auto read=[&](unsigned y,unsigned x){assert(y<N::Height && x<N::Width);return logical[y*1216+x];};
    ZornLogicalScanout480::RestoreRows scratch{};
    ZornLogicalScanout480::expandForRestoreWith(reinterpret_cast<uint8_t*>(scalar.data()),read);
    ZornLogicalScanout480::expandForRestoreCached(reinterpret_cast<uint8_t*>(cached.data()),read,scratch);
    assert(scalar==cached);
    for(size_t i=N::NativeBytes/4;i<scalar.size();i++)assert(scalar[i]==0xdeadbeef);
    namespace V=ZornVigMediaGeometry;namespace Q=ZornQseedScanout;
    uint32_t geometry[V::Words]{};geometry[0]=V::Observed;
    for(unsigned p=0;p<2;p++){
        auto r=geometry+1+p*V::PipeWords;
        r[V::SourceSize]=r[V::DestinationSize]=Q::pair(558,2480);
        r[V::SourceOrigin]=r[V::DestinationOrigin]=p*558;
        r[V::Address]=N::Front;r[V::Stride]=N::PhysicalPitch;
        r[V::Format]=0x237ff;r[V::Unpack]=0x03020001;r[V::Operation]=0x80000000;
        r[V::ScalerVersion]=0x3003;
    }
    Q::Configuration plan{};
    assert(Q::build(geometry,N::BackBytes,plan));
    assert(!Q::build(geometry,N::LogicalBytes-1,plan));
    for(unsigned p=0;p<2;p++){
        unsigned sx=0,sy=0;
        for(auto r:plan.pipes[p]){
            if(r.offset==ZornDpuHandoff321::PipeOffsets[p]+0xa00+0x10)sx=r.value;
            if(r.offset==ZornDpuHandoff321::PipeOffsets[p]+0xa00+0x14)sy=r.value;
        }
        assert(sx==2217231 && sy==sx);
    }
    geometry[1+V::Stride]=5760;assert(!Q::build(geometry,N::BackBytes,plan));
    puts("PASS complete NX logical seed/restore: distinct pitches, padding and bounds, scalar vs cached output, height-derived crop, dual-pipe QSEED, old K80 pitch refusal");
}
