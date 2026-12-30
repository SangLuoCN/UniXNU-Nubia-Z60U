"""Exercise the RAM1 display cells and the actual generated deferred worker."""
import ast
from pathlib import Path
import sys
import subprocess
import tempfile

import test_gpu_deferred26
from capture26 import swap

SCREEN = r'''
#include <cstdint>
static struct { unsigned state; } panicReason236;
static struct { unsigned long v_baseaddr; unsigned v_width,v_height,v_rowbytes,v_depth; } vinfo={
    0xffff000000001000UL,1116,2480,4464,32};
struct Hjt26Surface { unsigned width, height; };
bool hjt26_surface(Hjt26Surface *s,uintptr_t,unsigned w,unsigned h,unsigned,size_t,size_t) {
    *s={w,h};return true;
}
static unsigned cell,rects;
void rsc_stage_rect(Hjt26Surface *,unsigned x,unsigned y,unsigned w,unsigned h,unsigned) {
    assert(x>=126+cell*320 && x+w<=350+cell*320 && x+w<=1116);
    assert(y>=1820 && y+h<=1984 && y+h<2000);
    ++rects;
}
'''
CALLS = r'''
static unsigned emitted;
void nx6_emit(unsigned code,int error,uint64_t a,uint64_t b){
    assert(!error && !b);
    if((emitted++%2)==0)assert(code==0x187 && a==120000);
    else assert(code==0x188 && a==unsigned(stageResult));
}
void nx26_diag_lane(unsigned lane,unsigned val){
    assert(lane==2);
    if(emitted%2)assert(val==0xbb);
    else assert(val==(stageResult?0xbc:0xbe));
    cell=lane;
    render_cell(lane,val);
    events.push_back(val==0xbb?4:6);
}
'''
CHECK = r'''
    for(cell=0;cell<3;++cell)for(unsigned code=0;code<256;++code){
        rects=0;render_cell(cell,code);assert(rects>=5 && rects<=15);
    }
    rects=0;render_cell(3,0);render_cell(2,256);panicReason236.state=1;
    render_cell(2,0xbb);panicReason236.state=0;vinfo.v_height=100;
    render_cell(0,0xf0);assert(rects==0);vinfo.v_height=2480;
'''


def main(path):
    here=Path(__file__).resolve().parent
    source=path.read_text()
    start=source.index('namespace {\nvoid nx721jGpuDeferredWorker26')
    worker=source[start:]
    tree=ast.parse(Path(test_gpu_deferred26.__file__).read_text())
    parts={n.targets[0].id:n.value.value for n in ast.walk(tree) if isinstance(n,ast.Assign)
           and isinstance(n.targets[0],ast.Name) and isinstance(n.value,ast.Constant)}
    cells=(here/'NX721JDiagLanes26.inc').read_text().replace('nx26_diag_lane','render_cell')
    checks=swap(parts['checks'],'int main(){','int main(){\n'+CHECK)
    with tempfile.TemporaryDirectory() as temp:
        root=Path(temp)
        file=root/'lanes.cpp'
        file.write_text(parts['harness']+SCREEN+cells+CALLS+worker+checks)
        subprocess.run(['xcrun','clang++','-std=c++17','-I',here,'-Wall','-Wextra','-Werror',
                        '-fsanitize=address,undefined',file,'-o',root/'test'],check=True)
        subprocess.run([root/'test'],check=True)
    print('PASS 768 display codes stay in separate lanes, no PID1 overlap, bad geometry and panic refused; GPU submission BC versus BE')


if __name__=='__main__':main(Path(sys.argv[1]))
