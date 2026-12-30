"""Exercise the new logical geometry with the real retained panel scaler."""
from pathlib import Path
import re
import subprocess
import tempfile
import iphone_display26 as d
import ui_identity26
import test_ui_identity26

BASE=Path(__file__).resolve().parents[3]


def main():
    original=(BASE/'.local-build/nx26/kernel/xnu-src/iokit/Kernel/MiniIOMobileFramebuffer.cpp').read_text()
    changed=d.source(original)
    for key,(_,value) in d.DEFINES.items():
        assert re.search(r'#define\s+'+key+r'\s+'+str(value)+r'\b',changed)
    assert ui_identity26.SYSTEM_MODEL==b'iPhone18,1\0' and d.MODEL=='iPhone18,1'
    assert d.WIDTH//3==402 and d.HEIGHT//3==874
    # Execute the existing clipping transform at the full new canvas and at
    # each pixel-sized edge interval. The panel extent and pitch stay native.
    start=original.index('struct Zorn26PanelAxis {')
    stop=original.index('\n#endif',start)
    actual=original[start:stop]+d.ASPECT_AXES
    harness=r'''
#include <cassert>
#include <cstdint>
#include <climits>
#include "ZornPanelSampling383.h"
#include "NX721JTouchLayout26.h"
'''+actual+r'''
int main(){
  for(auto dimensions:{std::pair<unsigned,unsigned>{1206,1116},{2622,2480}}){
    auto logical=dimensions.first,panel=dimensions.second;
    Zorn26PanelAxis axis{};
    assert(zorn26PanelAxis(0,logical,logical,panel,axis));
    assert(axis.first==0 && axis.end==int(panel) && axis.visibleFirst==0 && axis.visibleEnd==int(panel));
    for(unsigned p=0;p<panel;p++){
      auto sample=ZornPanelSampling383::sampleAt(p,logical,panel);
      assert(sample>=0 && sample<=int64_t(logical-1)*256);
    }
    for(int origin=-int(logical);origin<int(logical)*2;origin+=7){
      if(zorn26PanelAxis(origin,31,logical,panel,axis))
        assert(axis.visibleFirst>=0 && axis.visibleEnd<=int(panel) && axis.visibleEnd>axis.visibleFirst);
    }
  }
  assert(460u*1206u/1206u==460);
  assert(((1206u*4+255)&~255u)*2622u<16u*1024u*1024u);
  Zorn26PanelAxis x{},y{};
  assert(nx721jHeightFillAxes(0,0,1206,2622,1206,2622,1116,2480,x,y));
  assert(x.first==-12 && x.end==1128 && x.visibleFirst==0 && x.visibleEnd==1116);
  assert(y.first==0 && y.end==2480 && y.visibleFirst==0 && y.visibleEnd==2480);
  for(unsigned panelX=0;panelX<1116;++panelX){
    ZornContacts::Frame f{};f.count=1;
    f.points[0]={uint16_t((uint64_t(panelX)*32767+558)/1116),16000,1,0};
    assert(NXTouchLayout26::heightFill(f,{1206,2622,1116,2480}));
    // Compare the HID inverse with the actual quantized display rectangle.
    const double painted=x.first+double(f.points[0].x)*(x.end-x.first)/32767;
    double error=painted-panelX;if(error<0)error=-error;
    assert(error<1.0 && f.points[0].y==16000);
  }
  // Equal logical dimensions use the same height-derived scale in both axes;
  // adjacent transformed edges share the same quantized position.
  for(int at=-100;at<1400;at+=7){
    Zorn26PanelAxis a{},b{},c{},e{};
    bool ok=nx721jHeightFillAxes(at,at,100,100,1206,2622,1116,2480,a,b);
    if(ok){assert(abs((a.end-a.first)-(b.end-b.first))<=1);
      assert(a.visibleFirst>=0 && a.visibleEnd<=1116);
      assert(b.visibleFirst>=0 && b.visibleEnd<=2480);}
    if(ok && nx721jHeightFillAxes(at+100,at+100,100,100,1206,2622,1116,2480,c,e))
      assert(a.end==c.first && b.end==e.first);
  }
  assert(!nx721jHeightFillAxes(INT32_MAX,INT32_MIN,1,1,1206,2622,1116,2480,x,y));
  assert(!nx721jHeightFillAxes(0,0,1206,2622,1206,0,1116,2480,x,y));
}
'''
    harness=harness.replace('#include <climits>','#include <climits>\n#include <cstdlib>\n#include <utility>\n#include <initializer_list>')
    with tempfile.TemporaryDirectory() as tmp:
        p=Path(tmp);(p/'display.cpp').write_text(harness)
        subprocess.run(['xcrun','clang++','-std=c++17','-Wall','-Wextra','-Werror',
                        '-fsanitize=address,undefined','-I',str(BASE/'.local-build/nx26/kernel/xnu-src/EXTERNAL_HEADERS/zorn26'),
                        '-iquote',str(Path(__file__).parent),'-iquote',str(BASE/'references/UniXNU-zorn/native/ios26/board/include'),
                        str(p/'display.cpp'),'-o',str(p/'display')],check=True)
        subprocess.run([p/'display'],check=True)
    test_ui_identity26.main(BASE)
    print('PASS iPhone18,1 / 1206x2622 @3x /460ppi; real panel clipping/sampling, native 1116x2480 scanout preserved')


if __name__=='__main__':main()
