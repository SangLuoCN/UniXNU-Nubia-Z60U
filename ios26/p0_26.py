"""Explicit build profiles for the NX721J graphics bring-up. Default stays RAM10."""
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path
import json
from firmware26 import require, sha

HERE = Path(__file__).resolve().parent
PROFILE = ContextVar('nx_graphics_profile', default='RAM10')
# The captured-resource path already owns a pinned workloop. No second storage
# owner, GPU-specific CDC device, legacy data writer or 300s test session.
RESOURCES = (
    'zorn26_commanddb_resources=1', 'zorn26_commanddb_resources_only=1',
    'zorn26_rsc_managed=1', 'zorn26_clock_prefix=1', 'zorn26_domain_prefix=1',
    'zorn26_gpu_cpu_memory_prep=1', 'zorn26_register_maps=1', 'zorn26_gpu_guarded_maps=1',
)
import gpu_native26
# The optional K80 CPU memory experiment creates a second FHG owner.
# NativeBoardStage already requires its own complete graph and zero page.
PROFILES = {'RAM10': (), 'RAM11': RESOURCES,
            'RAM12': tuple(x for x in RESOURCES if x!='zorn26_gpu_cpu_memory_prep=1')+gpu_native26.FLAGS}


PROFILES['RAM13']=PROFILES['RAM12']
PROFILES['RAM14']=PROFILES['RAM13']
PROFILES['RAM15']=PROFILES['RAM14']
PROFILES['RAM16']=PROFILES['RAM15']
PROFILES['RAM17']=PROFILES['RAM16']
PROFILES['RAM18']=PROFILES['RAM17']
PROFILES['RAM19']=PROFILES['RAM18']
PROFILES['RAM20']=PROFILES['RAM19']
PROFILES['RAM21']=PROFILES['RAM20']
PROFILES['RAM22']=PROFILES['RAM21']
PROFILES['RAM23']=PROFILES['RAM22']
PROFILES['RAM24']=PROFILES['RAM23']
PROFILES['RAM25']=PROFILES['RAM24']
PROFILES['RAM26']=PROFILES['RAM25']
PROFILES['RAM27']=PROFILES['RAM26']
PROFILES['RAM28']=PROFILES['RAM27']
PROFILES['RAM29']=PROFILES['RAM28']
PROFILES['RAM30']=PROFILES['RAM29']
PROFILES['RAM31']=PROFILES['RAM30']
PROFILES['RAM32']=PROFILES['RAM31']
import gpu_mapping26

def mapped():
    return PROFILE.get() in ('RAM14', 'RAM15', 'RAM16', 'RAM17', 'RAM18', 'RAM19', 'RAM20', 'RAM21', 'RAM22', 'RAM23', 'RAM24', 'RAM25', 'RAM26', 'RAM27', 'RAM28', 'RAM29', 'RAM30', 'RAM31', 'RAM32')

def qtb():
    return PROFILE.get() in ('RAM15', 'RAM16', 'RAM17', 'RAM18', 'RAM19', 'RAM20', 'RAM21', 'RAM22', 'RAM23', 'RAM24', 'RAM25', 'RAM26', 'RAM27', 'RAM28', 'RAM29', 'RAM30', 'RAM31', 'RAM32')

def gx():
    return PROFILE.get() in ('RAM16', 'RAM17', 'RAM18', 'RAM19', 'RAM20', 'RAM21', 'RAM22', 'RAM23', 'RAM24', 'RAM25', 'RAM26', 'RAM27', 'RAM28', 'RAM29', 'RAM30', 'RAM31', 'RAM32')

def cp():
    return PROFILE.get() in ('RAM17', 'RAM18', 'RAM19', 'RAM20', 'RAM21', 'RAM22', 'RAM23', 'RAM24', 'RAM25', 'RAM26', 'RAM27', 'RAM28', 'RAM29', 'RAM30', 'RAM31', 'RAM32')

def zap():
    return PROFILE.get() in ('RAM18', 'RAM19', 'RAM20', 'RAM21', 'RAM22', 'RAM23', 'RAM24', 'RAM25', 'RAM26', 'RAM27', 'RAM28', 'RAM29', 'RAM30', 'RAM31', 'RAM32')

def validation():
    return PROFILE.get() in ('RAM19', 'RAM20', 'RAM21', 'RAM22', 'RAM23', 'RAM24', 'RAM25', 'RAM26', 'RAM27', 'RAM28', 'RAM29', 'RAM30', 'RAM31', 'RAM32')

def rsc_isolation():
    return PROFILE.get() in ('RAM20', 'RAM21', 'RAM22', 'RAM23', 'RAM24', 'RAM25', 'RAM26', 'RAM27', 'RAM28', 'RAM29', 'RAM30', 'RAM31', 'RAM32')

def present():
    return PROFILE.get() in ('RAM21', 'RAM22', 'RAM23', 'RAM24', 'RAM25', 'RAM26', 'RAM27', 'RAM28', 'RAM29', 'RAM30', 'RAM31', 'RAM32')

def handoff():
    return PROFILE.get() in ('RAM22', 'RAM23', 'RAM24', 'RAM25', 'RAM26', 'RAM27', 'RAM28', 'RAM29', 'RAM30', 'RAM31', 'RAM32')

def snapshot():
    return PROFILE.get() in ('RAM23', 'RAM24', 'RAM25', 'RAM26', 'RAM27', 'RAM28', 'RAM29', 'RAM30', 'RAM31', 'RAM32')

def pipeline():
    return PROFILE.get() in ('RAM24', 'RAM25', 'RAM26', 'RAM27', 'RAM28', 'RAM29', 'RAM30', 'RAM31', 'RAM32')

def snapshot_lock():
    return PROFILE.get() in ('RAM25', 'RAM26', 'RAM27', 'RAM28', 'RAM29', 'RAM30', 'RAM31', 'RAM32')

def poster_cache():
    return PROFILE.get() in ('RAM26', 'RAM27', 'RAM28', 'RAM29', 'RAM30', 'RAM31', 'RAM32')

def poster_deferred():
    return PROFILE.get() in ('RAM27', 'RAM28', 'RAM29', 'RAM30', 'RAM31', 'RAM32')

def checkpoint_budget():
    return PROFILE.get()=='RAM32'

def retained_checkpoint():
    return PROFILE.get() in ('RAM31','RAM32')

def scan_runtime():
    return PROFILE.get() in ('RAM30', 'RAM31', 'RAM32')

def handoff_runtime():
    return PROFILE.get() in ('RAM29', 'RAM30', 'RAM31', 'RAM32')

def full_display():
    return PROFILE.get() in ('RAM28', 'RAM29', 'RAM30', 'RAM31', 'RAM32')


def native():
    return PROFILE.get() in ('RAM12', 'RAM13', 'RAM14', 'RAM15', 'RAM16', 'RAM17', 'RAM18', 'RAM19', 'RAM20', 'RAM21', 'RAM22', 'RAM23', 'RAM24', 'RAM25', 'RAM26', 'RAM27', 'RAM28', 'RAM29', 'RAM30', 'RAM31', 'RAM32')


def mounted():
    return PROFILE.get() in ('RAM13', 'RAM14', 'RAM15', 'RAM16', 'RAM17', 'RAM18', 'RAM19', 'RAM20', 'RAM21', 'RAM22', 'RAM23', 'RAM24', 'RAM25', 'RAM26', 'RAM27', 'RAM28', 'RAM29', 'RAM30', 'RAM31', 'RAM32')



@contextmanager
def build_profile(name):
    require(name in PROFILES, 'Unknown graphics profile')
    token = PROFILE.set(name)
    try:
        yield
    finally:
        PROFILE.reset(token)


def arguments():
    return PROFILES[PROFILE.get()]


def strip_verified(value):
    selected = arguments()
    if not selected:
        return value
    tokens = value.split()
    require(tuple(tokens[-len(selected):]) == selected, 'Wrong GPU stage flags or order')
    keys = [w.partition('=')[0] for w in tokens]
    require(len(set(keys)) == len(keys) and 'zorn26_gpu_cdc' not in keys and
            'zorn26_data_write' not in keys and 'nx721j-cow-data=1' in tokens and
            'zorn26_trial_seconds=0' in tokens and 'nx721j-ram-log=1' in tokens and
            'zorn_wdt=1' in tokens and 'zorn26_prearmed_recovery=1' in tokens,
            'Conflicting NX GPU trial options')
    return ' '.join(tokens[:-len(selected)])


def root_source(text):
    if not arguments():
        return text
    from capture26 import swap
    anchor = 'namespace {\nvoid nx721jGpuDeferredWorker26'
    fragment=(HERE/'NX721JResources11.inc').read_text()
    for n in ('NX721JDpuRoute26.h','NX721JQseed26.h'):
        header=(HERE/n).read_text().replace('#pragma once','')
        if full_display() and n=='NX721JQseed26.h':
            import native_display28
            header=native_display28.with_pitch_plan(header,'surface.pitch')
        fragment=swap(fragment, '#include "'+n+'"',header)
    text=swap(text,anchor,fragment+'\n'+anchor)
    text=swap(text, '    nx6_emit(0x188,0,submitted?1:0,0);',
                '    nx6_emit(0x188,0,submitted?1:0,0);\n    nx11Observe(submitted);')
    if native():text=gpu_native26.root(text)
    if handoff():
        import scanout_handoff26
        text=scanout_handoff26.kernel_probe(text)
    if mounted():
        text+='\n'+(HERE/'NX721JMounted13.inc').read_text()
        text=swap(text,'    nx6_emit(0x189,(int)actual.preparationRaw,','''    nx6_emit(0x1ef,int(actual.stage.providerClaimRaw),
            (uint64_t(actual.stage.boardConstructionRaw)<<32)|actual.stage.phase,
            (actual.stage.providerClaimRequested?1u:0u)|(actual.stage.providerClaimAttempted?2u:0u)|
            (actual.stage.providerClaimHeld?4u:0u)|(actual.stage.gpuGmuShareParentObserved?8u:0u));
    nx6_emit(0x189,(int)actual.preparationRaw,''')
    return text


def display_source(text):
    if not arguments():
        return text
    text += '\n' + (HERE/'NX721JDpuProbe11.inc').read_text()
    if present():
        import gpu_present26
        text=gpu_present26.display(gpu_native26.display(text))
        if snapshot():
            import gpu_snapshot26
            text=gpu_snapshot26.display(text)
            if pipeline():
                import gpu_pipeline26
                text=gpu_pipeline26.display(text)
                if snapshot_lock():
                    import gpu_snapshot_lock26
                    text=gpu_snapshot_lock26.display(text)
                if full_display():
                    import native_display28
                    text=native_display28.telemetry_framebuffer(native_display28.framebuffer(text))
                    if scan_runtime():
                        import native_scan30
                        text=native_scan30.display(text)
                    if retained_checkpoint():
                        import native_checkpoint31
                        text=native_checkpoint31.display(text)
                    if checkpoint_budget():
                        import native_budget32
                        text=native_budget32.display(text)
                return text
            return text
        return text
    return gpu_native26.display(text) if native() else text


def receipt():
    return dict(profile=PROFILE.get(), panel_fdt=measured_panel(), gpu_args=list(arguments()),
                sources={n:sha(HERE/n) for n in ('p0_26.py','NX721JResources11.inc','NX721JDpuProbe11.inc',
                'NX721JQseed26.h','NX721JDpuRoute26.h','gpu_arc26.py','gpu_sources26.py','gpu_topology26.py','NX721JDomains11.inc')+(gpu_native26.FILES if native() else ())+(('NX721JMounted13.inc',) if mounted() else ())+(gpu_mapping26.FILES if mapped() else ())+(('gpu_qtb26.py',) if qtb() else ())+(('gpu_gx26.py',) if gx() else ())+(('gpu_cp26.py',) if cp() else ())+(('gpu_zap26.py',) if zap() else ())+(('gpu_validation26.py',) if validation() else ())+(('gpu_rsc26.py',) if rsc_isolation() else ())+(('gpu_present26.py',) if present() else ())+(('scanout_handoff26.py',) if handoff() else ())+(('gpu_snapshot26.py','NX721JFrameStats23.h') if snapshot() else ())+(('gpu_pipeline26.py','NX721JPixelAudit24.h') if pipeline() else ())+(('gpu_snapshot_lock26.py',) if snapshot_lock() else ())+(('NX721JStock26.m','NX721JPosterCache26.h') if poster_cache() else ())+(('NX721JStock27.m',) if poster_deferred() else ())+(('native_display28.py','NX721JDisplayGeometry28.h','NX721JDisplayRecord28.h','NX721JLive28.h','NX721JMetalProbe28.m','NX721JMetalProbe28.metal') if full_display() else ())+(('native_handoff29.py','NX721JCadence29.h') if handoff_runtime() else ())+(('native_scan30.py',) if scan_runtime() else ())+(('native_checkpoint31.py',) if retained_checkpoint() else ())+(('native_budget32.py',) if checkpoint_budget() else ())},
                commanddb_capture=True, managed_rsc=True, clocks_requested=True,
                domains_requested=True, dpu_read_only=not full_display(), gpu_runtime_enabled=native(),
                metal_render_verified=False, dpu_latch_verified=False, hardware_verified=False)


def archive(work,out):
    import shutil
    from ram_trace26 import window
    trace=json.loads((out/'checks/ram-trace.json').read_text())
    info=json.loads((out/'boot/verified.json').read_text())
    strip_verified(info['args'])
    require(trace['profile']==PROFILE.get() and
            (trace['relative_lba'],trace['absolute_lba'])==window(PROFILE.get()),
            'Wrong GPU diagnostic extent')
    report=receipt()
    report.update(trial_id=trace['trial_id'],kernel_sha256=trace['kernel_sha256'],
                  boot_sha256=sha(out/'boot/boot.img'))
    require(report['boot_sha256']==info['boot_sha256'],'Boot readback changed')
    import capture10,ram_trace26
    dest=out/'source'
    dest.mkdir()
    emitted=dest/'emitted'
    emitted.mkdir()
    capture10.headers(emitted)
    ram_trace26.headers(emitted,PROFILE.get())
    proof=json.loads((out/'checks/objects.json').read_text())
    require(all(sha(emitted/n)==digest for n,digest in proof['emitted_headers'].items()),
            'Wrong emitted diagnostic headers')
    for n in report['sources']:
        shutil.copyfile(HERE/n,dest/n)
    for n in ['gpu-start/NX721JGpuRootPlatform26.cpp','NX721JIPhoneDisplay26.cpp']:
        shutil.copyfile(work/'progress'/n,dest/Path(n).name)
    for n in ('gpu_start26.py','gpu_prepare26.py','ram_trace26.py','capture10.py',
              'build_iphone_display26.py','package26.py','iphone_display26.py','trial26.py',
              'read_trace26.py','collect_ram_trace26.py','live_cdc26.py','desktop10.py'):
        shutil.copyfile(HERE/n,dest/n)
    (out/'checks/graphics.json').write_text(json.dumps(report,indent=2)+'\n')


def validate_panel(nodes):
    from gpu_topology26 import cells
    def reg(name):
        return tuple(cells(nodes[name]['reg']))
    require(reg('/soc/clock-controller@100000')==(0x100000,0x1f4200) and
            reg('/soc/clock-controller@af00000')==(0xaf00000,0x20000),
            'Display clock windows differ')
    require(reg('/soc/qcom,mdss_mdp@ae00000')[:2]==(0xae00000,0x84000) and
            reg('/soc/qcom,mdss_dsi_ctrl0@ae94000')[-2:]==(0xae36000,0x300),
            'Display controller mapping differs')
    require(reg('/soc/apps-smmu@15000000')==(0x15000000,0x100000),'APPS SMMU aperture changed')
    require(reg('/reserved-memory/splash_region')==(0,0xe3940000,0,0x2b00000) and
            tuple(cells(nodes['/soc/qcom,smmu_sde_unsec_cb']['iommus']))[1:]==(0x1c00,2),
            'Display reservation or SID differs')


def measured_panel():
    from gpu_topology26 import LIVE_SHA, parse_fdt
    path=HERE.parents[2]/'.local-build/nx26/gpu-live-20261230/live.dtb'
    require(sha(path)==LIVE_SHA, 'NX721J live FDT changed')
    validate_panel(parse_fdt(path.read_bytes()))
    return LIVE_SHA
