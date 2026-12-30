"""Prepare the NX721J GPU using the existing, staged signed-root owner.

Emits an explicit, default-off preparation entry. Actual runtime continuation
is deliberately not enabled until remaining consumer tables are adapted.
"""
import argparse,json
from pathlib import Path
from firmware26 import require,sha
from gpu_topology26 import LIVE_SHA
HERE=Path(__file__).resolve().parent

DEFERRED_ENTRY = r'''
namespace {
void nx721jGpuDeferredWorker26(void *context,wait_result_t)
{
    auto *platform=static_cast<IOService *>(context);
    printf("NX721J GPU preparation waiting delay-ms=%u; no preparation performed yet\n",
           NX721JGpuPreparationDelayMs26);
    IOSleep(NX721JGpuPreparationDelayMs26);
    zorn26_boot_stage328(0xbb);
    printf("NX721J GPU preparation delay elapsed; entering measured-input admission\n");
    const bool submitted=ZornRootPlatform26::stageGpuOnly(*platform);
    printf("NX721J GPU deferred preparation submitted=%u\n",submitted);
    zorn26_boot_stage328(0xbc);
    platform->release();
    (void)thread_terminate(current_thread());
}
}
extern "C" bool nx721j_gpu_platform_prepare26(IOService *platform)
{
    unsigned selected=0,rootSelected=0,clocks=0;
    if(!PE_parse_boot_argn("nx721j-gpu-prepare",&selected,sizeof(selected)))return true;
    PE_parse_boot_argn("zorn26_root",&rootSelected,sizeof(rootSelected));
    PE_parse_boot_argn("zorn26_owned_clocks",&clocks,sizeof(clocks));
    if(!platform || !nx721jGpuPreparationSelected(selected,rootSelected,clocks))return false;
    platform->retain();
    thread_t thread=THREAD_NULL;
    const auto raw=kernel_thread_start(nx721jGpuDeferredWorker26,platform,&thread);
    if(raw!=KERN_SUCCESS){platform->release();return false;}
    thread_deallocate(thread);
    printf("NX721J GPU preparation deferred worker queued; actual preparation pending\n");
    return true; // Thread queued only; not a GPU preparation or hardware result.
}
'''

ROOT_OWNER_ENTRY = r'''
#include "NX721JGpuAdmission26.h"
#include <IOKit/IOLib.h>
// Reuse the owner that actually staged this signed NX721J root. Do not create
// another root/CDC owner or consume the root creator's one-shot flag again.
bool ZornRootPlatform26::stageGpuOnly(IOService &platform)
{
    unsigned selected=0,rootSelected=0,clocks=0;
    PE_parse_boot_argn("nx721j-gpu-prepare",&selected,sizeof(selected));
    PE_parse_boot_argn("zorn26_root",&rootSelected,sizeof(rootSelected));
    PE_parse_boot_argn("zorn26_owned_clocks",&clocks,sizeof(clocks));
    if(!nx721jGpuPreparationSelected(selected,rootSelected,clocks))return false;
    if(!preemption_enabled() || ml_at_interrupt_context() || !ml_get_interrupts_enabled() ||
       IOService::getPlatform()!=&platform || !OSDynamicCast(IODTPlatformExpert,&platform) ||
       !zorn26_signed_root_selected())return false;
    using namespace ZornRootWindow26;
    auto root=IORegistryEntry::fromPath("/",gIODTPlane);
    if(!root || !property(*root,"compatible",NativeCompatible,sizeof(NativeCompatible)))return false;
    auto chosen=IORegistryEntry::fromPath("chosen",gIODTPlane,nullptr,nullptr,root.get());
    if(!chosen || !property(*chosen,"zorn26,root-image-sha256",ImageSha256,sizeof(ImageSha256)) ||
       !property(*chosen,"zorn26,root-window",WindowBytes,sizeof(WindowBytes)))return false;
    constexpr uint8_t measured[]={NX_SOURCE_DIGEST};
    const char *paths[]={"arm-io/gpu","arm-io/gmu","arm-io/gpucc","gcc","soc/rsc", "command-db", "arm-io/gpu-smmu"};
    for(const char *path:paths){
        auto node=IORegistryEntry::fromPath(path,gIODTPlane,nullptr,nullptr,root.get());
        if(!node || !property(*node,"nx721j,source-fdt-sha256",measured,sizeof(measured))){
            printf("NX721J GPU preparation missing measured input %s\n",path);return false;
        }
    }
    auto *owner=__atomic_load_n(&retainedRootPlatform,__ATOMIC_ACQUIRE);
    if(!owner || owner->platform_!=&platform || owner->root_!=root.get() ||
       !owner->creator_ || !__atomic_load_n(&owner->rootInputsStaged_,__ATOMIC_ACQUIRE)){
        printf("NX721J GPU preparation refused: matching staged root owner unavailable\n");
        return false;
    }
    // stageGpuBoard retains its own atomic one-attempt gate and actual worker
    // status; successful root input staging alone never reports GPU readiness.
    const bool submitted=owner->stageGpuBoard();
    printf("NX721J GPU preparation submitted=%u storage-owner=reused-staged-root\n",submitted);
    return submitted; // Only the actual preparation thread's submission result.
}
'''


def generate(base,out,*,ram_trace=False,k80_identity=False):
    ref=base/'references/UniXNU-zorn';source=ref/'native/ios26/board/ZornRootPlatform26.cpp'
    text=source.read_text();anchor='    static bool stage(IOService &);'
    require(text.count(anchor)==1,'Root platform source drift')
    text=text.replace(anchor,anchor+'\n    static bool stageGpuOnly(IOService &);')
    anchor='    bool pinned_=false;'
    require(text.count(anchor)==1,'Root state declaration drift')
    text=text.replace(anchor,'    bool rootInputsStaged_=false;\n'+anchor)
    anchor='    const bool staged=result.phase==ZornRootStartup26::Phase::InputsStaged && result.inputsStaged;'
    require(text.count(anchor)==1,'Actual root staging result drift')
    text=text.replace(anchor,anchor+'\n    __atomic_store_n(&owner->rootInputsStaged_,staged,__ATOMIC_RELEASE);')
    log_anchor='    owner.gpuStatus_.workerReturned=true;IOLockUnlock(owner.gpuGate_);'
    require(text.count(log_anchor)==1,'GPU preparation completion source drift')
    text=text.replace(log_anchor,log_anchor+'\n    printf("NX721J GPU preparation result input=%x prep=%x phase=%u clocks=%x xo=%u\\n", actual.inputRaw,actual.preparationRaw,actual.stage.phase,actual.stage.clocksRaw,actual.stage.xoCoreInitialized);')
    digest=','.join('0x'+LIVE_SHA[i:i+2] for i in range(0,64,2))
    body=ROOT_OWNER_ENTRY.replace('NX_SOURCE_DIGEST',digest)
    out.mkdir(parents=True,exist_ok=False)
    if k80_identity:
        # Local quoted include, only for the recompiled root and GPU consumer.
        import k80_identity26 as k80
        original=base/'.local-build/nx26/kernel/nx-headers'/k80.HEADER
        (out/k80.HEADER).write_text(k80.consumer_header(ref,original.read_text()))
    emitted=text+body+DEFERRED_ENTRY
    if ram_trace:
        import ram_trace26
        emitted=ram_trace26.gpu(emitted)
    import p0_26
    if ram_trace:emitted=p0_26.root_source(emitted)
    (out/'NX721JGpuRootPlatform26.cpp').write_text(emitted)
    (out/'NX721JGpuAdmission26.h').write_bytes((HERE/'NX721JGpuAdmission26.h').read_bytes())
    platform=base/'.local-build/nx26/kernel/xnu-src/iokit/Kernel/GenericARMPE.cpp';s=platform.read_text()
    anchor='    zorn26_cpu_presenter_start(this);';require(s.count(anchor)==1,'Platform startup source drift')
    s='extern "C" { class IOService; bool nx721j_gpu_platform_prepare26(IOService *); }\n'+s
    s=s.replace(anchor,anchor+'\n    if(!nx721j_gpu_platform_prepare26(this))\n        printf("NX721J GPU preparation refused; CPU presenter retained\\n");')
    if p0_26.mounted():
        # The mounted-root callback owns the only scheduling site in RAM13.
        s=platform.read_text()
        require('nx721j_gpu_platform_prepare26' not in s,'Unintended early GPU selector')
    (out/'NX721JGpuGenericARMPE.cpp').write_text(s)
    record=dict(builder=sha(Path(__file__)),source=sha(source),platform_source=sha(platform),
        emitted={p.name:sha(p) for p in out.iterdir() if p.is_file()},
        selector='nx721j-gpu-prepare=1',requires_owned_clocks=True,
        preparation_delay_ms=0 if p0_26.native() else 120000,
        existing_staged_root_owner_reused=True,additional_root_owner_created=False,
        root_staging_result_verified=True,cdc_not_restarted=True,
        gpu_runtime_continuation=p0_26.native(),hardware_verified=False)
    (out/'gpu-start.json').write_text(json.dumps(record,indent=2)+'\n')
    return record


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--workspace',type=Path,default=HERE.parents[2]);p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();print(json.dumps(generate(a.workspace.resolve(),a.output.resolve()),indent=2))
if __name__=='__main__':main()
