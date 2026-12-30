"""Replay K80's unmanaged TCS overlap and check the emitted NX20 scheduler."""
from pathlib import Path
import sys,subprocess,tempfile
from gpu_rsc26 import isolated
from check_graphics_trace26 import evaluate

def test(root,ref):
    wifi=(ref/'native/wifi/ZornWifi26.inc').read_text()
    iris=(ref/'native/video/platform/ZornIrisDevice26.cpp').read_text()
    completion=(ref/'native/ios26/board/ZornGen7RpmhCompletion.cpp').read_text()
    assert 'IOSleep(3000);' in wifi and 'const unsigned tcs = 0;' in wifi and 'r[kRscTcs / 4] = 7u;' in wifi
    assert 'IOSleep(5000);' in iris and 'kRsc = 0x17a20000ULL;' in iris
    assert 'if (!p || !p->linked_' in completion and 'forward_stopped_,true' in completion
    owner=(root/'NX721JUfsOwner26.cpp').read_text()
    assert '#include "NX721JWifiPlatform20.inc"' in owner
    assert '    zorn26_iris_schedule();' not in owner and owner.count('    zorn26_wifi_schedule();')==1
    for name in ('zorn26_buttons_schedule();','zorn26_audio_schedule();','zorn26_touch_platform_start(IOService::getPlatform());'):
        assert name in owner
    actual=(root/'NX721JWifiPlatform20.inc').read_text()
    assert isolated(wifi)==actual
    runtime=(root/'NX721JGen7RscRuntime26.cpp').read_text()
    original=(ref/'native/ios26/board/ZornGen7RscRuntime26.cpp').read_text()
    anchor='bool ZornGen7RscRuntime26::forwardAllowed() const'
    assert runtime[runtime.index(anchor):]==original[original.index(anchor):]
    code=r"""
#include <cassert>
#include <cstdint>
static unsigned pool,net;
static uint32_t zorn_direct_wc_enabled=1, zorn_direct_io_coherent=0,zorn_wifi_stats[2];
namespace zorn_wifi26{unsigned gScheduled;void wifiThread(){assert(false);}}
namespace zorn_wifi_net{void ensureNetworkStack(){++net;}}
static void zorn_adreno_init_pool(unsigned bytes){assert(bytes==(1u<<30));++pool;}
using clock_sec_t=uint64_t;using clock_usec_t=uint32_t;
static void clock_get_calendar_microtime(clock_sec_t *s,clock_usec_t *){*s=2000000000;}
static void clock_set_calendar_microtime(clock_sec_t,clock_usec_t){assert(false);}
#define ZORN_BUILD_EPOCH_ULL 1800000000
"""+actual[actual.index('static void zorn26_wifi_schedule() {'):]+runtime[runtime.index('static uint64_t nx20RscStop;'):runtime.index('void ZornGen7RscRuntime26::latchNativeFault()')]+r"""
int main(){
 for(unsigned i=0;i<100;++i)zorn26_wifi_schedule();
 assert(pool==1 && net==1 && !zorn_direct_wc_enabled && zorn_direct_io_coherent==2);
 assert(zorn_wifi_stats[0]==uint32_t(-26));
 assert(!nx20FirstRscStop());nx20RecordRsc(2,1);nx20RecordRsc(1,0);
 assert(nx20FirstRscStop()==0x200000001ULL);
}
"""
    with tempfile.TemporaryDirectory() as d:
        target=Path(d)/'test'
        subprocess.run(['xcrun','clang++','-std=c++17','-fsanitize=address,undefined','-fno-sanitize-recover=all','-x','c++','-','-o',target],input=code.encode(),check=True)
        subprocess.run([target],check=True)
    e=[dict(code='20A',result=0,a=0xffffffe6,b=0),dict(code='209',result=0,a=0,b=0)]
    assert evaluate(e)['observations']['rsc_irq_health']=='observed'
    e.append(dict(code='209',result=1,a=0x200000001,b=11))
    assert evaluate(e)['observations']['rsc_irq_health']=='check'
    print('PASS staged RAM20 scheduler x100, no unmanaged Wi-Fi/Iris dispatch, one GPU pool/network stack, unchanged RSC guards, first fault retention and late fault classification')
if __name__=='__main__':test(*map(Path,sys.argv[1:]))
