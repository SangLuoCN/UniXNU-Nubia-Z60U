"""Execute the actual K80/NX row renderer against a per-channel full-frame reference."""
from pathlib import Path
import sys,subprocess
src=Path(sys.argv[1]).read_text();root=Path.cwd()
native="targetPitch" in src
a=src.index('static inline uint32_t\nblend(');b=src.index('struct Zorn26PanelAxis',a)
# Drop the preprocessor opening that belongs to the next declaration.
helper=src[a:b].rsplit('#if defined(ZORN_IOS26)',1)[0]
a=helper.index('static void\nseedLogical482') if 'static void\nseedLogical482' in helper else -1
if a>=0:
 b=helper.index('\n}',a)+2
 helper=helper[:a]+helper[b:]
a=src.index('struct RowJob {');b=src.index('\n#if defined(ZORN_IOS26)',src.index('\n}\n',src.index('IOMobileFramebuffer::drawRows(',a)))
rows=src[a:b]
mock=r"""
#define ZORN_IOS26 1
#include <cstdint>
#include <cassert>
#include <cstring>
#include <cstdio>
#include <vector>
#include <algorithm>
#include "ZornPanelSampling383.h"
#include "ZornLogicalScanout480.h"
#include "NX721JPixelAudit24.h"
static NxPixelAudit24::Frame nx24Frame;
"""
decl=r"""
struct RowJob;
struct IOMobileFramebuffer {
 unsigned fPanelHeight=2480,fRowBytes=4464;
 unsigned fPanelWidth=1116;
 bool fDiff=false;
 uint32_t fColumn[1206]{},fDiffPixels=0,fDiffLeft=0,fDiffRight=0,fDiffTop=0,fDiffBottom=0;
 uint16_t fColumnWeight[1206]{};
 void drawRows(const RowJob*,int32_t,int32_t,uint32_t*);
};
"""
main=r"""
int main(){
 IOMobileFramebuffer fb;
 const unsigned pitch=4864,h=2622;
 std::vector<uint32_t> input(pitch*h/4),output(1116*2480),scratch(1206+1116+64);
 RowJob job{};job.pixels=reinterpret_cast<const uint8_t*>(input.data());
 job.target=reinterpret_cast<uint8_t*>(output.data());job.stride=pitch;
 job.sw=1206;job.sh=h;job.px0=-12;job.px1=1128;job.py0=0;job.py1=2480;
 job.cx0=0;job.cx1=1116;job.visibleRowFirst=0;job.visibleRowEnd=2480;job.filter=true;job.repeatRowOffset=1206;
 for(unsigned i=0;i<1116;i++){
  auto at=sample_at(i-job.px0,job.sw,job.px1-job.px0);
  fb.fColumn[i]=at>>8;fb.fColumnWeight[i]=((at>>8)+1<job.sw)?at&255:0;
 }
 for(unsigned kind=0;kind<5;kind++){
  unsigned random=0x172569;
  for(unsigned y=0;y<h;y++)for(unsigned x=0;x<1206;x++){
   random=random*1664525u+1013904223u;
   input[y*pitch/4+x]=kind==0?random:kind==1?0xff775511:
    kind==2?(x<600?0xff123456:0xffabcdef):
    kind==3?(y%2?0xff00ffff:0xffcc3311):(0xff000000u|((x*255/1206)<<16)|(y*255/h));
  }
  nx24Frame={};
  fb.drawRows(&job,0,2480,scratch.data());
  assert(nx24Frame.checked==64 && !nx24Frame.mismatch && nx24Frame.sourceSum==nx24Frame.destSum);
  for(unsigned y=0;y<2480;y++)for(unsigned x=0;x<1116;x++){
   auto ay=sample_at(y,h,2480);unsigned y0=ay>>8,y1=std::min(y0+1,h-1);
   auto x0=fb.fColumn[x],x1=std::min(x0+1,1205u);
   auto mix=[](uint32_t a,uint32_t b,unsigned w){uint32_t v=0;for(unsigned k=0;k<4;k++)v|=((((a>>(k*8))&255)*(256-w)+((b>>(k*8))&255)*w)>>8)<<(k*8);return v;};
   auto expected=mix(mix(input[y0*pitch/4+x0],input[y1*pitch/4+x0],ay&255),
                     mix(input[y0*pitch/4+x1],input[y1*pitch/4+x1],ay&255),fb.fColumnWeight[x]);
   if(output[y*1116+x]!=expected){printf("FAIL kind %u x %u y %u got %x expected %x\n",kind,x,y,output[y*1116+x],expected);return 1;}
  }
 }
 // Corrupt one selected output pixel, verify detection at the same frame point.
 auto y=2480/16u,x=1116/16u;
 const auto previous=output[y*1116+x];output[y*1116+x]^=0x010000;
 nx24Frame={};
 { NxPixelAudit24::Row<RowJob> audit{job,y,4464,1116,2480,nx24Frame}; }
 assert(nx24Frame.mismatch==1 && nx24Frame.checked==8);
 output[y*1116+x]=previous;
 std::vector<uint8_t> clone(4096);
 nx24Frame={};nx24Frame.copy(reinterpret_cast<uint8_t*>(input.data()),clone.data(),4096);
 assert(nx24Frame.sourceMoved>0);
 memcpy(clone.data(),input.data(),4096);nx24Frame={};
 nx24Frame.copy(reinterpret_cast<uint8_t*>(input.data()),clone.data(),4096);
 assert(!nx24Frame.sourceMoved);
 puts("PASS actual K80/NX optimized drawRows on all pixels of 5 full 1206x2622 frames");
}
"""
if native:
 main=main.replace(' RowJob job{};',' RowJob job{};job.targetPitch=4464;job.targetWidth=1116;job.targetHeight=2480;')
 anchor=' puts("PASS actual K80/NX optimized drawRows'
 at=main.index(anchor)
 main=main[:at]+r'''
 // Native logical target has different dimensions AND pitch. Include every
 // bottom row, row padding, and a guard after the allocation.
 std::vector<uint32_t> logical(1216*2622+1024,0xdeadbeef);
 job.target=reinterpret_cast<uint8_t*>(logical.data());
 job.targetPitch=4864;job.targetWidth=1206;job.targetHeight=2622;
 job.px0=job.py0=0;job.px1=job.cx1=1206;job.py1=2622;
 job.logical=job.unscaled=true;job.repeatRowOffset=0;
 fb.drawRows(&job,0,2622,scratch.data());
 for(unsigned y=0;y<2622;y++){
  for(unsigned x=0;x<1206;x++)assert(logical[y*1216+x]==input[y*1216+x]);
  for(unsigned x=1206;x<1216;x++)assert(logical[y*1216+x]==0xdeadbeef);
 }
 for(unsigned i=1216*2622;i<logical.size();i++)assert(logical[i]==0xdeadbeef);
'''+main[at:]
out=Path(sys.argv[2]);out.write_text(mock+helper+decl+rows+main)
subprocess.run(['xcrun','clang++','-std=c++17','-O1','-fsanitize=address,undefined','-fno-sanitize-recover=all',
 '-iquote',root/'references/Z60U-26.6.2/ios26','-iquote',root/'.local-build/nx26/kernel/nx-board-include','-iquote',root/'.local-build/nx26/kernel/xnu-src/EXTERNAL_HEADERS/zorn26',out,'-o',out.with_suffix('')],check=True)
subprocess.run([out.with_suffix('')],check=True)
