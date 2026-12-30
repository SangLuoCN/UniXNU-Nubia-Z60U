"""Execute the actual first-scan wrapper; no unconfirmed request may enter DPU."""
from pathlib import Path
import tempfile,subprocess,sys
s=Path(sys.argv[1]).read_text()
a=s.index('static bool nx31Present(');b=s.index('\n}',a)+2;body=s[a:b]
code=r"""
#include <cassert>
#include <cstdint>
#include <cstdio>
struct MiniIOSurface {unsigned sid=9;};
static unsigned zorn_dpu_smmu_state=0,zorn_dpu_zc_stats[8]{},checkpoints,entered,returned;
static bool permit=false;
static bool nx31Checkpoint(unsigned c,uint64_t a,uint64_t b){
 assert(c==0x240 && a==(1ULL<<32|10) && b==(10ULL<<32|10));++checkpoints;return permit;
}
static void nx6_emit(unsigned c,int err,uint64_t a,uint64_t b){
 assert(c==0x241 && !err && a==(1ULL<<32|9) && !b);++returned;
}
namespace ZornDpuSmmu26{
static bool tryPresent(MiniIOSurface *s,const int32_t*,const int32_t*,unsigned w,unsigned h,bool coh){
 assert(s->sid==9 && w==1206 && h==2622 && coh);++entered;return true;
}
}
"""+body+r"""
int main(){
 MiniIOSurface surface;int32_t rect[4]{};
 for(unsigned i=0;i<12;i++)assert(!nx31Present(&surface,rect,rect,1206,2622,true,1,10,10,10));
 assert(checkpoints==12 && !entered && !returned);
 permit=true;assert(nx31Present(&surface,rect,rect,1206,2622,true,1,10,10,10));
 assert(checkpoints==13 && entered==1);
 assert(nx31Present(&surface,rect,rect,1206,2622,true,1,10,10,10));
 assert(checkpoints==13 && entered==2);
 puts("PASS even >8 unconfirmed first requests remain blocked; an acknowledged entry enables later ordinary requests");
}
"""
with tempfile.TemporaryDirectory() as tmp:
 p=Path(tmp)/'test'
 subprocess.run(['xcrun','clang++','-x','c++','-std=c++17','-O1','-fsanitize=address,undefined','-fno-sanitize-recover=all','-','-o',p],input=code.encode(),check=True)
 subprocess.run([p],check=True)
a=s.index('static bool zorn26AcquireRows421(');b=s.index('\n}',a)+2
cpu=s[a:b];assert 'if (nxCpuCoh31 &&' in cpu and 'static constexpr bool nxCpuCoh31=false' in s
assert 'const bool gpuCoh = gZornFbCoh &&' in s
print('PASS explicit CPU cache policy is separate from the unchanged GPU/DPU coherence guard')
