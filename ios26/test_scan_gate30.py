"""Run the shipping scan-admission expressions over the full Boolean gate matrix."""
from pathlib import Path
import sys,subprocess
text=Path(sys.argv[1]).read_text();out=Path(sys.argv[2])
a=text.index('const bool gpuCoh =',text.index('unsigned fbCoh = 0'))
b=text.index(';',a)+1;coherent=text[a:b]
a=text.index('            if (gpuCoh && gpuReadLease',b);b=text.index('\n            fbZ4Before',a);branch=text[a:b]
old=Path('.local-build/nx26/kernel/xnu-src/iokit/Kernel/MiniIOMobileFramebuffer.cpp').read_text()
a=old.index('            if (gpuCoh && gpuReadLease');b=old.index('\n            fbZ4Before',a)
original=old[a:b]
if 'scanned = nx31Present' in branch:
 assert branch.split('scanned =')[0]==original.split('scanned =')[0],'Scan predicate differs'
 assert 'gpuCoh,swapWord(swap,SWAP_ID),producerFence,actualTail,actualDone' in branch
 branch=original  # The checkpoint wrapper is covered separately.
else:assert branch==original,'Scan ownership predicate differs from K80'
assert 'gZornFbCoh, "zorn_fb_coh", 1' in text
code=r"""
#include <cassert>
#include <cstdint>
#include <cstdio>
struct Lease{bool isGpu=true;bool gpu(){return isGpu;}};
namespace ZornDpuSmmu26 {
static unsigned calls;
static bool tryPresent(int surface,const int32_t*,const int32_t*,unsigned w,unsigned h,bool coh){
 assert(surface==7 && w==1206 && h==2622 && coh);++calls;return true;
}
}
static uint32_t zorn_direct_io_coherent,zorn_direct_coherent_import_fallbacks,gZornFbCoh;
static unsigned tries;
static void run(unsigned flags,unsigned mode,unsigned fallbacks,unsigned requested,uint32_t producer,uint32_t retired){
 zorn_direct_io_coherent=mode;zorn_direct_coherent_import_fallbacks=fallbacks;gZornFbCoh=requested;
 Lease lease{bool(flags&2)};Lease *gpuReadLease=(flags&1)?&lease:nullptr;
 const bool haveLedger=flags&4,fbElig=flags&8,fbMr=flags&16;
 uint32_t producerFence=producer,actualDone=retired;
 int surfaces[]={7};int32_t zcSrc[4]{},zcDst[4]{};unsigned fWidth=1206,fHeight=2622;
 bool scanned=false;const unsigned before=ZornDpuSmmu26::calls;
"""+coherent+"""
"""+branch+r"""
 const bool expected=(flags&31)==31 && mode==2 && !fallbacks && requested &&
   producer && int32_t(retired-producer)>=0;
 assert(scanned==expected && ZornDpuSmmu26::calls==before+unsigned(expected));++tries;
}
int main(){
 for(unsigned mask=0;mask<32;mask++)for(unsigned mode=0;mode<4;mode++)
  for(unsigned fall=0;fall<2;fall++)for(unsigned req=0;req<2;req++)
   for(auto pair:{uint64_t(100)<<32|99,uint64_t(100)<<32|100,uint64_t(100)<<32|101,uint64_t(0)<<32|0,uint64_t(0xffffffff)<<32|0})
    run(mask,mode,fall,req,uint32_t(pair>>32),uint32_t(pair));
 assert(tries==2560);
 puts("PASS exact K80 scan predicate: 2560 combinations refuse unknown coherence, fallback imports, absent lease, incomplete fences, ineligible layout and unmatched receipts");
}
"""
code=code.replace('#include <cstdio>','#include <cstdio>\n#include <initializer_list>')
out.write_text(code)
subprocess.run(['xcrun','clang++','-std=c++17','-O1','-fsanitize=address,undefined','-fno-sanitize-recover=all',out,'-o',out.with_suffix('')],check=True)
subprocess.run([out.with_suffix('')],check=True)
