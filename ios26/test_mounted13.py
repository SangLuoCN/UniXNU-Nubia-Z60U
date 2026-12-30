"""Run the actual signed-root callback in a host harness, including one-shot failure."""
import sys,subprocess,tempfile,json
from pathlib import Path


def test(release,work):
    root=(release/'source/NX721JGpuRootPlatform26.cpp').read_text()
    gpu=(work/'progress/gpu-start/NX721JGpuGenericARMPE.cpp').read_text()
    writer=(release/'source/emitted/NX721JTraceStore26.inc').read_text()
    assert 'nx721j_gpu_platform_prepare26' not in gpu
    site='if(nxRamSelected())nx13MountedGpu();'
    assert writer.count(site)==1 and writer.index('nxUsbPush(0x100,')<writer.index(site)
    assert writer.index('if (!zorn26_platform_trial_admit() || !nxContext())')<writer.index(site)
    assert root.count('nx721j_gpu_platform_prepare26(platform)')==1
    assert 'IOSleep(NX721JGpuPreparationDelayMs26)' not in root
    assert 'nx12PrepareRun()' in root and 'ready && ZornRootPlatform26::stageGpuOnly' in root
    owner=(work/'progress/gpu-sources/NX721JUfsOwner26.cpp').read_text()
    run=owner[owner.index('extern "C" bool nx12PrepareRun()'):]
    assert 'RootRegistered' in run and 'RootRefused' not in run and 'wait<400' not in run
    assert run.index('if(!bound)')<run.index('nxReadSku12()')<run.index('kernel_thread_start(nxMonitor12')
    assert run.index('zorn26_gmu_deferred_ready252')<run.index('zorn26_gmu_validate_smr_after_checkpoint()')
    s=r'''
#include <cassert>
#include <cstdlib>
#include <cstdio>
static unsigned requests,calls,events;
static int mode;
struct IOService {
 static IOService *getPlatform(){++requests;static IOService s;return mode?&s:nullptr;}
};
static bool nx721j_gpu_platform_prepare26(IOService *s){assert(s);++calls;return mode==2;}
static void nx6_emit(int code,int error,unsigned platform,unsigned ok){
 assert(code==0x1ed && int(platform)==(mode!=0) && int(ok)==(mode==2));
 assert(error==(mode==2?0:-1));++events;
}
'''+root[root.index('extern "C" void nx13MountedGpu()'):]+r'''
int main(int argc,char **argv){
 assert(argc==2);mode=atoi(argv[1]);
 for(unsigned i=0;i<100;++i)nx13MountedGpu();
 assert(calls==unsigned(mode!=0) && events==1 && requests==1);
}
'''
    with tempfile.TemporaryDirectory() as tmp:
        d=Path(tmp)
        (d/'hook.cpp').write_text(s)
        subprocess.run(['xcrun','clang++','-std=c++17','-fsanitize=address,undefined','-fno-sanitize-recover=all',
                        d/'hook.cpp','-o',d/'hook'],check=True)
        for i in range(3):subprocess.run([d/'hook',str(i)],check=True)
    print('PASS emitted mounted callback: trace first, no platform-start trigger, absent platform, queue failure, success, 100 calls/one attempt')
if __name__=='__main__':test(*(Path(p) for p in sys.argv[1:]))
