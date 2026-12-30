"""Native execution only for the explicit RAM12 profile. Keep K80 device checks and NX storage."""
from pathlib import Path
import json,shutil
from capture26 import swap
from firmware26 import require,sha
import gpu_power26

HERE=Path(__file__).parent
FLAGS=(
    'nx721j-native=1','zorn26_gpu_guarded_smmu_id=1','zorn26_gpu_guarded_smmu_reserve=1',
    'zorn26_gpu_smmu_context_read=1','zorn26_gpu_guarded_gmu_clocks=1','zorn26_gpu_guarded_cx_timer=1',
    'zorn26_gpu_gmu_context_image=1','zorn26_gpu_gmu_direct_seed=1','zorn26_gpu_masked_global_irq=1',
    'zorn26_smmu_active_faults=1','zorn26_gmu_context_irq=1','zorn26_gmu_blocked_stream=1',
    'zorn26_gmu_program_bank=1','zorn26_gmu_observe_reset=1','zorn26_gmu_deferred_valid=21',
    'zorn_gpu_dvfs=0',
)
FILES=('gpu_native26.py','gpu_power26.py','NX721JRuntime12.inc','NX721JPower12.h','NX721JDisplay12.inc')


def generate(base,out):
    kernel=base/'.local-build/nx26/kernel'
    ref=base/'references/UniXNU-zorn/native/ios26/board'
    power=gpu_power26.generate(base,out)
    shutil.copyfile(HERE/'NX721JPower12.h',out/'NX721JPower12.h')
    shutil.copyfile(kernel/'xnu-src/iokit/Kernel/houji-ufs-root/battery/HoujiSmemSurvey.h',out/'HoujiSmemSurvey.h')
    shutil.copyfile(kernel/'NX721JVideo26.h',out/'NX721JVideo26.h')
    owner=(kernel/'NX721JUfsOwner26.cpp').read_text()
    # The direct application publisher checks the active thread and phase at
    # six milestones. Observe them without replacing the ownership checks.
    anchor='    __atomic_store_n(&p.gate.requested, point, __ATOMIC_RELEASE);'
    owner=swap(owner,anchor,'''    extern void nx12Checkpoint(unsigned);
    nx12Checkpoint(point);
'''+anchor)
    runtime=(HERE/'NX721JRuntime12.inc').read_text()
    import p0_26
    if p0_26.mounted():
        begin=runtime.index('    bool bound=false;')
        end=runtime.index('    const int rc=nxReadSku12();',begin)
        runtime=runtime[:begin]+"""
    auto *owner=__atomic_load_n(&rootLookupOwner,__ATOMIC_ACQUIRE);
    if(!owner){nx6_emit(0x1ee,-1,0,0);return false;}
    const auto state=owner->readStatus();
    const bool bound=state.phase==ZornUfsOwner26::Phase::RootRegistered &&
        state.rootBindReturned && state.root.registrationReturned &&
        state.root.device!=static_cast<dev_t>(-1);
    nx6_emit(0x1ee,bound?0:-2,unsigned(state.phase),
        (state.rootBindReturned?1u:0u)|(state.root.registrationReturned?2u:0u));
    if(!bound)return false;
""" + runtime[end:]
    if p0_26.mapped():
        import gpu_mapping26
        gpu_mapping26.check_topology(gpu_power26.dt.parse_fdt((base/'.local-build/nx26/gpu-live-20261230/live.dtb').read_bytes()))
        runtime=gpu_mapping26.monitor(runtime)
    if p0_26.cp():
        import gpu_cp26
        runtime=gpu_cp26.runtime(runtime)
    owner+='\n'+runtime+'''
void nx12Checkpoint(unsigned point) {nx6_emit(0x1e9,0,point,0);}
'''
    (out/'NX721JUfsOwner26.cpp').write_text(owner)
    # Only look at display registers inside the actual resource lease. Release
    # it before publishing the GPU service when the CPU still owns scanout.
    lease=(ref/'include/ZornDisplayRegisterResources324.inc').read_text()
    start=lease.index('    if (!zorn26_read_display_gcc325(state.platform, record[L::GccBefore]))')
    end=lease.index('    const auto acquire = setDisplayRegisterResources(true);',start)
    lease=lease[:start]+'''    if(!nx12ReadDisplayGcc(state.platform,record[L::GccBefore]))
        return finish(L::ClockUnavailable,kIOReturnIOError);
'''+lease[end:]
    start=lease.index('    if (!zorn26_read_display_gcc325(state.platform, record[L::GccHeld]))')
    end=lease.rindex('    const auto raw = setDisplayRegisterResources(false);')
    lease=lease[:start]+'''    const bool held=nx12ReadDisplayGcc(state.platform,record[L::GccHeld]);
    if(held)nx12ObserveHeld(state.platform);
'''+lease[end:]
    lease=swap(lease,'    if (!zorn26_read_display_gcc325(state.platform, record[L::GccAfter]))',
        '''    if(!held)return finish(L::HeldClockUnavailable,kIOReturnIOError);
    if(!nx12ReadDisplayGcc(state.platform,record[L::GccAfter]))''')
    lease=lease.replace('    namespace R = ZornRuntimeDisplayCadence344;','').replace('    namespace H = ZornDisplayHeldTiming335;','')
    (out/'NX721JDisplayResources12.inc').write_text('''extern "C" bool nx12ReadDisplayGcc(IOService *,uint32_t &);
extern "C" void nx12ObserveHeld(IOService *);
'''+lease)
    path=out/'NX721JGen7DarwinBoardOwner.cpp'
    s=swap(path.read_text(),'#include "ZornDisplayRegisterResources324.inc"','#include "NX721JDisplayResources12.inc"')
    # Keep all original checks; phase 83 vs 88 is never collapsed to a bool.
    s=swap(s,'Zorn26RecordKnownImageResult(image);if(image)return 83;',
           'Zorn26RecordKnownImageResult(image);nx6_emit(0x1eb,int(image),83,0);if(image)return 83;')
    s=swap(s,'client = board.probeDisplayRegisterResources325();',
           'client = board.probeDisplayRegisterResources325();\n                                nx6_emit(0x1eb,int(client),87,0);')
    path.write_text('extern "C" void nx6_emit(unsigned,int,unsigned long long,unsigned long long);\n'+s)
    worker=out/'NX721JGen7StartupOwner26.cpp'
    body=worker.read_text()
    chain=('smmuPm','domainProbe','contextViews','gmuColdClocks','gmuAhb','cxTimer',
           'rootPages','sparseArenas','gmuImage','gmuFirmwareSeed','gmuFirmwareHolds','nativeGlobalSmmuIrq')
    events=['        if(s->%sReturned)nx6_emit(0x1e7,int(s->%sReturn),%d,0);'%(key,key,i+1)
            for i,key in enumerate(chain)]
    marker='        nx6_emit(0x1df,int(s->registerMappingsReturn),nx11Pair(s->cxGdscCoreReturn,s->smmuPowerReturn),mask);'
    worker.write_text(swap(body,marker,marker+'\n'+'\n'.join(events)))
    api=(ref/'ZornGen7AppIo26.cpp').read_text()
    api=swap(api,'    return done(dispatchRaw);', """
    if(method==NativeAdrenoMethodSubmit || method==NativeAdrenoMethodSubmitBatch){
        static uint32_t successes=0,failures=0;
        const bool ok=!dispatchRaw && output && outputBytes>=sizeof(NativeAdrenoAbiSubmitReply);
        const uint32_t n=__atomic_add_fetch(ok?&successes:&failures,1u,__ATOMIC_RELAXED);
        if(n<=6 || !(n&(n-1))){
            const char *process=proc_best_name(current_proc());
            unsigned role=!process?0:!strcmp(process,"backboardd")?1:!strcmp(process,"SpringBoard")?2:
                !strcmp(process,"PosterBoard")?3:!strncmp(process,"MercuryPoster",13)?4:5;
            nx6_emit(0x1e8,int(dispatchRaw),(uint64_t(role)<<32)|n,
                    ok?uint64_t(static_cast<const NativeAdrenoAbiSubmitReply *>(output)->fence):0);
        }
    }
    return done(dispatchRaw);""")
    (out/'NX721JGen7AppIo26.cpp').write_text('extern "C" void nx6_emit(unsigned,int,unsigned long long,unsigned long long);\n'+api)
    if p0_26.mapped():gpu_mapping26.record(out)
    if p0_26.qtb():
        import gpu_qtb26
        gpu_qtb26.instrument(out)
    if p0_26.gx():
        import gpu_gx26
        gpu_gx26.instrument(out)
    if p0_26.cp():gpu_cp26.instrument(ref,out)
    if p0_26.zap():
        import gpu_zap26
        gpu_zap26.instrument(out)
    if p0_26.validation():
        import gpu_validation26
        gpu_validation26.instrument(ref,out)
    if p0_26.rsc_isolation():
        import gpu_rsc26
        gpu_rsc26.instrument(base,ref,out)
    if p0_26.present() and (not p0_26.snapshot() or p0_26.snapshot_lock()):
        import gpu_present26
        gpu_present26.instrument(ref,out)
    return power


def root(text):
    begin=text.index('    printf("NX721J GPU preparation waiting delay-ms=')
    end=text.index('    printf("NX721J GPU deferred preparation submitted=',begin)
    text=text[:begin]+'''    nx6_emit(0x187,0,0,0);
    nx26_diag_lane(2,0xbb);
    const bool ready=nx12PrepareRun();
    if(!ready)nx6_emit(0x1e4,-3,0,0);
    const bool submitted=ready && ZornRootPlatform26::stageGpuOnly(*platform);
'''+text[end:]
    text=swap(text,'    nx11Observe(submitted);','''    if(ready)nx12FinishRun(submitted);
    nx11Observe(submitted);''')
    text=swap(text,'    nx11ReadDisplay();','    // Hardware reads run only inside the board owner display lease.')
    start=text.index('static void nx11ReadDisplay()')
    end=text.index('static void nx11Observe(bool submitted)',start)
    text=text[:start]+(HERE/'NX721JDisplay12.inc').read_text()+'\n'+text[end:]
    text=swap(text,'    nx6_emit(0x1d0,int(m.admissionRaw),','    if(m.optionPresent)nx6_emit(0x1d0,int(m.admissionRaw),')
    text=swap(text,'    if(raw || s.operationRaw)return;', '''    nx6_emit(0x1e6,int(s.providerRaw),nx11Pair(s.drvId,s.tcsOffset),
                     (s.providerReturned?1u:0u)|(s.providerOpened?2u:0u)|(s.descriptorObserved?4u:0u)|
                     (s.mappingReturned?8u:0u)|(s.mappingAccepted?16u:0u)|(s.revisionRead?32u:0u));
            if(raw || s.operationRaw)return;''')
    return '''#include "ZornDisplayHeldTiming335.h"
extern "C" bool nx12PrepareRun();
extern "C" unsigned nx12FinishRun(bool);
'''+text


def display(text):
    # K80's early mode does not publish a competing software accelerator.
    # CPU presenter stays registered for ordinary GOP copies and fallback.
    text=swap(text, 'const bool submitted=early==0 && publishAccelerator(&provider,false);',
        '''unsigned native=0;
        const bool nxNative=PE_parse_boot_argn("nx721j-native",&native,sizeof(native)) && native==1;
        const bool submitted=early==0 && !nxNative && publishAccelerator(&provider,false);''')
    text=swap(text,'if (!swaps || !presents || !gFramebuffer || !vinfo.v_baseaddr ||',
              'if (!gFramebuffer || !vinfo.v_baseaddr ||')
    text=swap(text,'        __atomic_fetch_add(&houji26Presents, 1ULL, __ATOMIC_RELEASE);', """
        if(producerFence) {
            static uint32_t count=0;
            const unsigned n=__atomic_add_fetch(&count,1u,__ATOMIC_RELAXED);
            if(n<=6 || !(n&(n-1))) {
                uint32_t tail=0,done=0;
                const bool known=zorn_gen7_present_ledger245(&tail,&done);
                nx6_emit(0x1ec,known?0:1,(uint64_t(n)<<32)|producerFence,(uint64_t(tail)<<32)|done);
            }
        }
        __atomic_fetch_add(&houji26Presents, 1ULL, __ATOMIC_RELEASE);""")
    return 'extern "C" void nx6_emit(unsigned,int,unsigned long long,unsigned long long);\n'+text
