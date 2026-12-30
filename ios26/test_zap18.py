"""Synthetic K80 state, USB heartbeat and generated kernel instrumentation tests."""
import sys, subprocess, tempfile
from pathlib import Path
from live10.livewire import Display
from check_graphics_trace26 import evaluate

def test(pkg,work):
    root=pkg/'source/emitted'
    cdc=(root/'NX721JCdc5.inc').read_text()
    tick=cdc[cdc.index('extern "C" void nx5_cdc_tick'):cdc.index('static void nxUsbWorker')]
    store=(root/'NX721JTraceStore26.inc').read_text()
    assert store.count('nx18Progress(')==12
    board=(work/'progress/gpu-sources/NX721JGen7DarwinBoardOwner.cpp').read_text()
    for sig,op in [('Zap','zap'),('Bootstrap','complete'),('Runtime','attached'),('KnownImage','image')]:
        anchor='Zorn26Record'+sig+'Result('+op+');'
        assert board.count(anchor)==1
        assert board.index(anchor)<board.index('zorn26_native_',board.index(anchor))<board.index('if('+op+')return',board.index(anchor))
    assert board.count('->authenticateHostZap(')==1
    # Use the real generated callback with the retained writer permanently
    # waiting for gHost.lock, then simulate recovery and a stopped writer.
    code=r"""
#include <cassert>
#include <cstdint>
static unsigned nxStopped,samples,frames,markers;
static uint64_t nx18Stage=(5ULL<<32)|9,t;
static uint64_t nxTime(){return t;}
static uint64_t mach_absolute_time(){return t;}
static void absolutetime_to_nanoseconds(uint64_t v,uint64_t *out){*out=v*1000;}
static unsigned nx30ReadScanGate(uint32_t*){return 0;}
static unsigned nx29ReadDpuInit(uint32_t*){return 0;}
static unsigned nx29ReadHandoff(uint32_t*){return 0;}
static void nx28ReadDisplayState(uint32_t *out){for(unsigned i=0;i<15;i++)out[i]=i+1;}
static bool nx28ReadCadence(uint32_t *out){for(unsigned i=0;i<9;i++)out[i]=i+1;return true;}
static void nx23ReadFrames(uint32_t *out){out[6]=3;out[8]=2;}
static void nxRamSample(){++samples;}
static void houji_framebuffer_counts(uint64_t *a,uint64_t *b){*a=t;*b=t+1;}
static void nx6_emit(unsigned code,int,uint64_t a,uint64_t b){
 assert(code==0x1a4 || (code>=0x220 && code<=0x224) || code==0x226 || code==0x227);
 if(code==0x220)assert(a==(1ULL<<32|2) && b==(3ULL<<32|4));
 if(code==0x221)assert(a==(11ULL<<32|12) && b==(13ULL<<32|15));
 if(code==0x222)assert(a==(2ULL<<32|3) && b==(4ULL<<32|5));
 if(code==0x223)assert(a==(1ULL<<32|9) && b==(7ULL<<32|8));
 if(code==0x224)assert(a==t && b==t);
 if(code==0x226)assert(a==(5ULL<<32|6) && b==(7ULL<<32|8));
 if(code==0x227)assert(a==(9ULL<<32|10) && b==14);
}
static void nxUsbPush(unsigned code,int err,uint64_t a,uint64_t b){
 assert(!err);
 if(code==0x205){assert(a==t && b==t+1);++frames;}
 else if(code==0x211){assert(a==(3ULL<<32) && b==(2ULL<<32));}
 else if(code==0x220){assert(a==(1ULL<<32|2) && b==(3ULL<<32|4));}
 else if(code==0x221){assert(a==(11ULL<<32|12) && b==(13ULL<<32|15));}
 else if(code==0x222){assert(a==(2ULL<<32|3) && b==(4ULL<<32|5));}
 else if(code==0x223){assert(a==(1ULL<<32|9) && b==(7ULL<<32|8));}
 else if(code==0x224){assert(a==t && b==t);}
 else {assert(code==0x206 && a==nx18Stage && b==nxStopped);++markers;}
}
"""+tick+r"""
int main(){
 for(t=0;t<75000000;t+=1000)nx5_cdc_tick(3,1,1);
 assert(frames==15 && markers==15 && !samples);
 nx18Stage=(11ULL<<32)|10;nx5_cdc_tick(3,1,1);
 assert(frames==16 && markers==16 && !samples);
 nxStopped=1;t+=5000000;nx5_cdc_tick(3,1,1);
 assert(frames==17 && markers==17 && samples==1);
}
"""
    with tempfile.TemporaryDirectory() as tmp:
        exe=Path(tmp)/'tick'
        subprocess.run(['xcrun','clang++','-x','c++','-std=c++17','-fsanitize=address,undefined','-fno-sanitize-recover=all','-o',exe,'-'],input=code.encode(),check=True)
        subprocess.run([exe],check=True)
    def event(c,a,b,rc=0):return dict(code=f'{c:X}',us=70000000,result=rc,a=a,b=b)
    # The v176 state reached prepare phase 7 but had no verified result.
    early=[event(0x1fc,7<<32,(5<<32)|4,-536870184),event(0x205,82,80),event(0x206,(5<<32)|9,0)]
    x=evaluate(early)
    assert x['observations']['zap_authentication']=='check' and x['observations']['bootstrap']=='missing'
    assert x['displayed_writes']==80 and x['writer_samples'][0]['verified']==9
    ok=[event(0x1fc,8<<32,(13<<32)|63),event(0x200,1<<32,2),event(0x202,0,0),event(0x203,8,(3<<32)|3)]
    x=evaluate(ok)
    assert all(x['observations'][k]=='observed' for k in ('zap_authentication','bootstrap','runtime_attachment','verified_image_fence'))
    assert not x['hardware_metal_proven'] and not x['dpu_direct_scanout_proven']
    ok[-1]['b']-=1
    assert evaluate(ok)['observations']['verified_image_fence']=='check'
    for i in range(0x1fc,0x207):
        text=list(Display().render(dict(frame=1,flags=0,segment_start=0,events=[event(i,1,2)],lost=0,ufs_lost=0)))
        assert text and f'[{i:X}]' in text[0]
    print('PASS RAM18 staged CDC callback, 75 s stalled UFS, recovery, stopped writer, K80 refusal, auth, fence mismatch and 11 event labels')

if __name__=='__main__':test(*map(Path,sys.argv[1:]))
