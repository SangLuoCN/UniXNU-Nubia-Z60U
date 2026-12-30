"""Exercise actual staged-copy source with a writer attempting access mid-copy."""
from pathlib import Path
import subprocess,sys,tempfile
def test(work,ref):
    source=(work/'progress/NX721JIPhoneDisplay26.cpp').read_text()
    ring=(work/'progress/gpu-sources/NX721JGen7HostRing26.cpp').read_text()
    sys.path.insert(0,str(Path(__file__).parent))
    import gpu_present26
    assert ring==gpu_present26.strict_ring((ref/'ZornGen7HostRing26.cpp').read_text())
    start=source.index('struct ZornStagedLayer420 {')
    end=source.index('\n#endif',start)
    body=source[start:end]
    assert source.index('const size_t bytes = zorn26StageScaledLayers420')<source.index('gpuReadLease->release();')
    code=r"""
#include <cassert>
#include <cstdint>
#include <cstring>
#include <mutex>
#include <thread>
#include <vector>
#include "NX721JPixelAudit24.h"
static NxPixelAudit24::Frame nx24Frame;
constexpr unsigned SWAP_LAYERS=4;
#define SWAP_SURFACE(layer) (layer)
static std::mutex issuer;
static unsigned attempts=0,writes=0;
static uint32_t swapWord(const uint8_t *p,unsigned i){return p[i];}
struct MiniIOSurface{
 struct Info {unsigned bytesPerRow=4864;} info;
 uint8_t *kpixels;unsigned sid=1;bool client=false;
};
struct Zorn26PixelSpan{uintptr_t address;size_t bytes;};
struct ZornCacheRows{unsigned first,end,layers;};
struct Plan{unsigned count=1;ZornCacheRows ranges[1]{{0,2622,1}};};
static bool houji26SurfaceStorage(MiniIOSurface &s,uintptr_t &base,size_t &bytes){
 base=uintptr_t(s.kpixels);bytes=4864*2622;return true;
}
template<class Info> bool zorn26PackedPixelSpan(Info &,uintptr_t base,size_t bytes,uintptr_t p,Zorn26PixelSpan &s){
 assert(base==p);s={p,bytes};return true;
}
static Plan zorn26SourceRows421(MiniIOSurface*,const uint8_t*,MiniIOSurface*const*,bool){return {};}
static void *interleavedCopy(void *dst,const void *src,size_t bytes){
 std::memcpy(dst,src,bytes/2);
 std::thread writer([&]{
  ++attempts;
  if(issuer.try_lock()){
   std::memset(const_cast<void*>(src),0xff,bytes);
   ++writes;issuer.unlock();
  }
 });
 writer.join();
 std::memcpy(static_cast<uint8_t*>(dst)+bytes/2,static_cast<const uint8_t*>(src)+bytes/2,bytes-bytes/2);
 return dst;
}
#define memcpy interleavedCopy
"""+body+r"""
#undef memcpy
int main(){
 constexpr unsigned extent=4864*2622;
 std::vector<uint8_t> src(extent,0x33),privateCopy(extent);
 MiniIOSurface surface;surface.kpixels=src.data();
 MiniIOSurface *layers[4]={&surface};
 uint8_t swap[4]={1};
 ZornStagedLayer420 result[4]{};
 assert(zorn26StageScaledLayers420(privateCopy.data(),extent,swap,layers,result)==extent);
 assert(attempts==1 && writes==1 && nx24Frame.sourceMoved>0);
 assert(privateCopy.front()==0x33 && privateCopy.back()==0xff);
 std::memset(src.data(),0x33,extent);nx24Frame={};result[0]={};
 issuer.lock();
 assert(zorn26StageScaledLayers420(privateCopy.data(),extent,swap,layers,result)==extent);
 assert(attempts==2 && writes==1 && !nx24Frame.sourceMoved);
 assert(result[0].pixels==privateCopy.data() && !result[0].firstRow);
 issuer.unlock();
 std::memset(src.data(),0xff,extent);
 for(auto c:privateCopy)assert(c==0x33);
 assert(!zorn26StageScaledLayers420(privateCopy.data(),extent-1,swap,layers,result));
 puts("PASS actual stage420: unlocked mid-copy writer reproduced mismatch, issuer excludes write, source can change after release while private image remains correct, insufficient capacity refused");
}
"""
    with tempfile.TemporaryDirectory() as d:
        exe=Path(d)/'test'
        subprocess.run(['xcrun','clang++','-std=c++17','-O1','-pthread','-fsanitize=address,undefined',
          '-fno-sanitize-recover=all','-iquote',Path(__file__).parent,'-x','c++','-','-o',exe],input=code.encode(),check=True)
        subprocess.run([exe],check=True)
if __name__=='__main__':test(*map(Path,sys.argv[1:]))
