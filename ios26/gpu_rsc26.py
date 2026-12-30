"""Limit direct DRV2 clients to the board GPU owner in the RAM20 diagnostic."""
from capture26 import swap
from firmware26 import require, sha

def isolated(wifi):
    a=wifi.index('static void zorn26_wifi_schedule() {')
    b=wifi.index('    thread_t thread = THREAD_NULL;',a)
    require('zorn_adreno_init_pool' in wifi[a:b] and 'zorn_wifi_net::ensureNetworkStack();' in wifi[a:b] and
            'kernel_thread_start(zorn_wifi26::wifiThread,' in wifi[b:] and wifi[b:].strip().endswith('}'),
            'K80 wireless startup changed')
    # Keep platform memory/coherence, clock and network framework startup.
    # Never start the unmanaged Wi-Fi worker or report the radio as ready.
    # Retain the original driver code in the link without dispatching it.
    # Dead stripping this internal function moves the pinned XNU RX segment.
    retained=swap(wifi[:b],'static void wifiThread(void *, wait_result_t)',
                  '__attribute__((used)) static void wifiThread(void *, wait_result_t)')
    return retained+'''    (void)&zorn_wifi26::wifiThread;
    zorn_wifi_stats[0] = (uint32_t)-26;
}
'''

def instrument(base,ref,out):
    wifi=ref.parents[1]/'wifi/ZornWifi26.inc'
    included=base/'.local-build/nx26/kernel/xnu-src/EXTERNAL_HEADERS/zorn26/ZornWifi26.inc'
    require(sha(wifi)==sha(included)=='7e56595247afb2447c6f070a2e0cf3a40475fe8f93df08c24fc1a1a05f1219f1',
            'Check actual Wi-Fi worker before isolating')
    (out/'NX721JWifiPlatform20.inc').write_text(isolated(wifi.read_text()))
    unit=out/'NX721JUfsOwner26.cpp'
    s=swap(unit.read_text(),'#include "ZornWifi26.inc"','#include "NX721JWifiPlatform20.inc"')
    s=swap(s,'    zorn26_iris_schedule();','    // RAM20: no unmanaged Iris TCS votes while the GPU owns DRV2.')
    s=swap(s,'extern "C" uint64_t nxGmuFirstStop();','''extern "C" uint64_t nxGmuFirstStop();
extern "C" uint64_t nx20FirstRscStop();''')
    s=swap(s,'    bool cpuCapped=false;', '''    bool reported=false;
    nx6_emit(0x20a,0,uint32_t(zorn_wifi_stats[0]),uint32_t(zorn_iris_stats[0]));
    bool cpuCapped=false;''')
    s=swap(s,'        IOSleep(T::SamplePeriodMS);','''        const uint64_t fault=nx20FirstRscStop();
        if(!reported && fault){nx6_emit(0x209,1,fault,seq);reported=true;}
        IOSleep(T::SamplePeriodMS);''')
    s=swap(s,'    nx6_emit(0x1fb,0,nxGmuFirstStop(),zorn26_gmu_context_irq_snapshot());','''    const uint64_t firstRsc=nx20FirstRscStop();
    nx6_emit(0x209,firstRsc?1:0,firstRsc,0);
    nx6_emit(0x1fb,0,nxGmuFirstStop(),zorn26_gmu_context_irq_snapshot());''')
    unit.write_text(s)
    # Capture only the first fault already reported by the original runtime.
    # No I/O, IPC, lock, retry or allocation in the native IRQ path.
    src=(ref/'ZornGen7RscRuntime26.cpp').read_text()
    anchor='void ZornGen7RscRuntime26::latchNativeFault()'
    src=swap(src,anchor,'''static uint64_t nx20RscStop;
extern "C" uint64_t nx20FirstRscStop(){return __atomic_load_n(&nx20RscStop,__ATOMIC_ACQUIRE);}
static void nx20RecordRsc(unsigned source,unsigned status){
    uint64_t clear=0;
    __atomic_compare_exchange_n(&nx20RscStop,&clear,(uint64_t(source)<<32)|status,false,
                                __ATOMIC_RELEASE,__ATOMIC_RELAXED);
}
'''+anchor)
    src=swap(src,'{__atomic_store_n(&nativeFault_,true,__ATOMIC_RELEASE);}',
             '{__atomic_store_n(&nativeFault_,true,__ATOMIC_RELEASE);nx20RecordRsc(1,0);}')
    src=swap(src,'rscFault_=status;__atomic_store_n(&rscFaultState_,2,__ATOMIC_RELEASE);',
             'rscFault_=status;__atomic_store_n(&rscFaultState_,2,__ATOMIC_RELEASE);nx20RecordRsc(2,status);')
    (out/'NX721JGen7RscRuntime26.cpp').write_text(src)
