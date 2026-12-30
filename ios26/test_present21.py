"""Test the exact presenter scope with a lease expiring inside show()."""
import sys,subprocess,tempfile,json
from pathlib import Path
from check_graphics_trace26 import evaluate

def test(kernel,work):
    src=work/'progress'
    display=(src/'NX721JIPhoneDisplay26.cpp').read_text()
    snap=json.loads((src/'gpu-prepare.json').read_text())['graphics']['profile'] in ('RAM23','RAM24')
    strict=json.loads((src/'gpu-prepare.json').read_text())['graphics']['profile'] in ('RAM25','RAM26')
    if snap and not strict:
        ring=(Path(__file__).resolve().parents[3]/'references/UniXNU-zorn/native/ios26/board/ZornGen7HostRing26.cpp').read_text()
        assert not (src/'gpu-sources/NX721JGen7HostRing26.cpp').exists()
        assert '16u * 1024 * 1024' in display and '"fb_stage_scaled", 1' in display
        assert display.index('if (bytes) {',display.index('const size_t bytes = zorn26StageScaledLayers420'))<display.index('gpuReadLease->release();')
    else: ring=(src/'gpu-sources/NX721JGen7HostRing26.cpp').read_text()
    profile=json.loads((src/'gpu-prepare.json').read_text())['graphics']['profile']
    assert ('"zorn_fb_coh", 1' if profile in ('RAM30', 'RAM31', 'RAM32') else '"zorn_fb_coh", 0') in display
    assert 'zorn26_surface_kernel_use(retained[i],1)' in display
    assert 'zorn26_surface_kernel_use(surfaces[i],-1)' in display
    assert display.index('zorn26_surface_kernel_use(surfaces[i],-1)')<display.index('MiniIOSurfaceDrop(surfaces[layer]);',display.index('zorn26_surface_kernel_use(surfaces[i],-1)'))
    assert ('hwCompleted >= producer' in ring)==(snap and not strict) and 'if(completed<tail)' in ring
    assert 'if (!s.tryLockPresentationIssuer())' in ring
    a=display.index('        if (completed && copied278 && producerFence)')
    b=display.index('\n        }',a)+10
    observer=display[a:b]
    assert 'zorn_gen7_present_ledger245' not in observer
    code=r"""
#include <cassert>
#include "ZornPresenterScope298.h"
struct Clock {uint64_t now(){return 1;}};
struct Cost{enum K{LeaseCall,LeaseWall,Acquire,Show};void attempt(){}void measure(K,uint64_t,uint64_t,Clock&){}};
static bool held;
static unsigned reports,received;
struct Lease {
 Lease(uint32_t){assert(!held);held=true;}
 ~Lease(){held=false;}
 bool ready(){return true;}bool gpu(){return true;}bool failed(){return false;}
};
struct Surface{unsigned sid;};
static void nx6_emit(unsigned code,int rc,uint64_t a,uint64_t b){
 assert(!held);
 if(code==0x1ec){++reports;received=rc;assert((a&0xffffffffu)>0);if(!rc)assert((b>>32)==(b&0xffffffffu));}
}
int main(){
 Clock clock;Cost cost;uint64_t observed=0,copies=0;
 for(unsigned i=0;i<1200;++i){
  Surface surface{1+i%2};Surface *layers[1]={&surface};
  uint32_t producerFence=i+9;
  bool writer=i!=6;
  auto outcome298=zorn26_present_frame298<1,Lease>(i,producerFence,1206,2622,layers,observed,clock,cost,
    [&]{return writer;},[]{},[](Surface*){return held;},
    [&](uint32_t *t,uint32_t *r){assert(held);*t=producerFence;*r=*t;return i!=5;},
    [&](uint32_t){return producerFence;},[&]{return copies;},[&](Lease*){assert(held);++copies;held=false;});
  bool completed=outcome298.completed,copied278=outcome298.copied;
  assert(!held && copied278==writer && completed==writer);
"""+observer+r"""
  if(i==5)assert(received==1);
 }
 assert(copies==1199 && reports==14);
}
"""
    with tempfile.TemporaryDirectory() as d:
        out=Path(d)/'test'
        subprocess.run(['xcrun','clang++','-std=c++17','-fsanitize=address,undefined','-fno-sanitize-recover=all',
            '-iquote',kernel/'xnu-src/EXTERNAL_HEADERS/zorn26','-iquote',kernel/'nx-board-include','-x','c++','-','-o',out],input=code.encode(),check=True)
        subprocess.run([out],check=True)
    library=src/'desktop10/libzornposter26.dylib'
    data=library.read_bytes()
    for forbidden in (b'CGGradientCreate',b'UIImageView',b'insertSubview:atIndex:',b'WallpaperMetalView',b'defaultATX',b'layoutSubviews',b'addBackground'):
        assert forbidden not in data,forbidden
    assert b'PBFPosterExtensionDataStore' in data
    driver=(src/'cow/NX721JCow26.cpp').read_text()
    assert 'NXDesktop26::prepare' not in driver and 'nx6_emit(0x20c,0,0,sparse.resident);' in driver
    assert 'tint(' not in (src/'cow/NX721JDesktop26.h').read_text()
    assert json.loads((src/'cow.json').read_bytes())['home_snapshot_conditional_pages']==0
    print('PASS real presenter scope, 1200 rotates, locked snapshot, unknown ledger and busy writer, stock poster views and no snapshot tint')
if __name__=='__main__':test(*map(Path,sys.argv[1:]))
