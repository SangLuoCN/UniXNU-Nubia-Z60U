"""Append-only startup diagnostics for the isolated 23G90 RAM trial."""
import json
import shutil
from pathlib import Path

from capture26 import swap
from firmware26 import require, sha

HERE = Path(__file__).resolve().parent
FLAG = 'nx721j-ram-log=1'
REL, ABS, COUNT = 14945280, 122170112, 512
PROFILE = 'RAM1'
EXTRA = ('NX721JRamTrace26.inc', 'NX721JDiagLanes26.inc')


def profile_name(isolated,k80):
    from p0_26 import PROFILE as graphics
    return ("RAM2" if k80 else "RAM1") if isolated else graphics.get()


def extras(profile):
    import live_cdc26
    import desktop10
    return EXTRA+(live_cdc26.HEADERS+desktop10.EXTRA if profile in ('RAM10', 'RAM11', 'RAM12', 'RAM13', 'RAM14', 'RAM15', 'RAM16', 'RAM17', 'RAM18', 'RAM19', 'RAM20', 'RAM21', 'RAM22', 'RAM23', 'RAM24', 'RAM25', 'RAM26', 'RAM27', 'RAM28', 'RAM29', 'RAM30', 'RAM31', 'RAM32') else ())+(("NX721JCowSamples26.inc","ZornPersistentRamBlockStore26.inc","ZornMigrationCatalog26.h") if profile in ('RAM3', 'RAM4', 'RAM5', 'RAM6', 'RAM7', 'RAM8', 'RAM9', 'RAM10', 'RAM11', 'RAM12', 'RAM13', 'RAM14', 'RAM15', 'RAM16', 'RAM17', 'RAM18', 'RAM19', 'RAM20', 'RAM21', 'RAM22', 'RAM23', 'RAM24', 'RAM25', 'RAM26', 'RAM27', 'RAM28', 'RAM29', 'RAM30', 'RAM31', 'RAM32') else ())


def window(profile):
    require(profile in ('RAM1', 'RAM2', 'RAM3', 'RAM4', 'RAM5', 'RAM6', 'RAM7', 'RAM8', 'RAM9', 'RAM10', 'RAM11', 'RAM12', 'RAM13', 'RAM14', 'RAM15', 'RAM16', 'RAM17', 'RAM18', 'RAM19', 'RAM20', 'RAM21', 'RAM22', 'RAM23', 'RAM24', 'RAM25', 'RAM26', 'RAM27', 'RAM28', 'RAM29', 'RAM30', 'RAM31', 'RAM32'),"Unknown RAM diagnostic region")
    offset=COUNT*('RAM1', 'RAM2', 'RAM3', 'RAM4', 'RAM5', 'RAM6', 'RAM7', 'RAM8', 'RAM9', 'RAM10', 'RAM11', 'RAM12', 'RAM13', 'RAM14', 'RAM15', 'RAM16', 'RAM17', 'RAM18', 'RAM19', 'RAM20', 'RAM21', 'RAM22', 'RAM23', 'RAM24', 'RAM25', 'RAM26', 'RAM27', 'RAM28', 'RAM29', 'RAM30', 'RAM31', 'RAM32').index(profile)
    return REL+offset, ABS+offset


def preflight(base,profile=PROFILE):
    import capture10
    old = capture10.gap_ok(base)
    require(REL == capture10.REL + COUNT and ABS == capture10.ABS + COUNT
            and ABS == 107224832 + REL and 14680320 < REL < REL + COUNT < 15466496,
            'Trace must be in the scanned gap after R10')
    rel,absolute=window(profile)
    require(absolute==rel+107224832 and rel+COUNT<15466496, "RAM trace outside gap")
    if profile=="RAM2":
        require(rel==REL+COUNT and absolute==ABS+COUNT,"RAM2 overlaps RAM1")
    if profile=="RAM3":
        require(rel==REL+2*COUNT and absolute==ABS+2*COUNT,"RAM3 overlaps previous logs")
    if profile=="RAM4":
        require((rel,absolute)==(14946816,122171648),"RAM4 overlaps previous logs")
    if profile=="RAM5":
        require((rel,absolute)==(14947328,122172160),"RAM5 overlaps previous logs")
    if profile=="RAM6":
        require((rel,absolute)==(14947840,122172672),"RAM6 overlaps previous logs")
    if profile=="RAM7":
        require((rel,absolute)==(14948352,122173184),"RAM7 overlaps previous logs")
    if profile=="RAM8":
        require((rel,absolute)==(14948864,122173696),"RAM8 overlaps previous logs")
    if profile=="RAM9":
        require((rel,absolute)==(14949376,122174208),"RAM9 overlaps previous logs")
    if profile=="RAM10":
        require((rel,absolute)==(14949888,122174720),"RAM10 overlaps previous logs")
    if profile=="RAM11":
        require((rel,absolute)==(14950400,122175232),"RAM11 overlaps previous logs")
    if profile=="RAM12":
        require((rel,absolute)==(14950912,122175744),"RAM12 overlaps previous logs")
    if profile=="RAM32":
        require((rel,absolute)==(14961152,122185984),"RAM32 overlaps previous logs")
    if profile=="RAM31":
        require((rel,absolute)==(14960640,122185472),"RAM31 overlaps previous logs")
    if profile=="RAM30":
        require((rel,absolute)==(14960128,122184960),"RAM30 overlaps previous logs")
    if profile=="RAM29":
        require((rel,absolute)==(14959616,122184448),"RAM29 overlaps previous logs")
    if profile=="RAM28":
        require((rel,absolute)==(14959104,122183936),"RAM28 overlaps previous logs")
    if profile=="RAM27":
        require((rel,absolute)==(14958592,122183424),"RAM27 overlaps previous logs")
    if profile=="RAM26":
        require((rel,absolute)==(14958080,122182912),"RAM26 overlaps previous logs")
    if profile=="RAM25":
        require((rel,absolute)==(14957568,122182400),"RAM25 overlaps previous logs")
    if profile=="RAM24":
        require((rel,absolute)==(14957056,122181888),"RAM24 overlaps previous logs")
    if profile=="RAM23":
        require((rel,absolute)==(14956544,122181376),"RAM23 overlaps previous logs")
    if profile=="RAM22":
        require((rel,absolute)==(14956032,122180864),"RAM22 overlaps previous logs")
    if profile=="RAM21":
        require((rel,absolute)==(14955520,122180352),"RAM21 overlaps previous logs")
    if profile=="RAM20":
        require((rel,absolute)==(14955008,122179840),"RAM20 overlaps previous logs")
    if profile=="RAM19":
        require((rel,absolute)==(14954496,122179328),"RAM19 overlaps previous logs")
    if profile=="RAM18":
        require((rel,absolute)==(14953984,122178816),"RAM18 overlaps previous logs")
    if profile=="RAM17":
        require((rel,absolute)==(14953472,122178304),"RAM17 overlaps previous logs")
    if profile=="RAM16":
        require((rel,absolute)==(14952960,122177792),"RAM16 overlaps previous logs")
    if profile=="RAM15":
        require((rel,absolute)==(14952448,122177280),"RAM15 overlaps previous logs")
    if profile=="RAM14":
        require((rel,absolute)==(14951936,122176768),"RAM14 overlaps previous logs")
    if profile=="RAM13":
        require((rel,absolute)==(14951424,122176256),"RAM13 overlaps previous logs")
    return old


def headers(d,profile=PROFILE):
    rel,absolute=window(profile)
    for name in EXTRA:
        shutil.copyfile(HERE / name, d / name)
    p = d/'NX721JTrace26.h'
    p.write_text(swap(p.read_text(),'Base = 122169600;  // R10 follows R9B',
                      f'Base = {absolute};  // {profile} reserved window'))
    p = d/'NX721JMilestones26.h'
    p.write_text(swap(p.read_text(),'return code == 0x118', '''return code == 0x180 || code == 0x181 || code == 0x186 ||
           code == 0x187 || code == 0x188 || code == 0x189 || code == 0x18a ||
           code == 0x118'''))
    p = d/'NX721JTraceStore26.inc'
    s = swap(p.read_text(), '57ULL * 262144 + 2560);',f'57ULL * 262144 + {rel-57*262144});')
    # Reserve event zero before early IOKit/BSD producers can submit samples.
    s = swap(s,'static unsigned nxClaim,','static unsigned nxClaim=1,')
    s = swap(s,'''static uint64_t nxTime(void) {
    uint64_t rem=zorn26_platform_trial_remaining_us();
    return rem <= 300000000ULL ? 300000000ULL-rem : 0;
}''','#include "NX721JRamTrace26.inc"')
    s = swap(s,'return zorn26_platform_recovery_ready() &&','return nxRamSelected() && nxTime()<300000000ULL && zorn26_platform_recovery_ready() &&')
    s = swap(s,'''    int seconds=0;
    if (!zorn26_platform_trial_admit() || !nxContext() || native_ufs_store_mode()!=2 ||
        !PE_parse_boot_argn("zorn26_trial_seconds",&seconds,sizeof(seconds)) || seconds!=300) return;
    nx6_emit(0x100,0,NxTrace::Base,NxTrace::Count);''','''    if (!zorn26_platform_trial_admit() || !nxContext()) {
        nx26_diag_lane(0,0xe0);
        return;
    }
    __atomic_store_n(&nxRamOrigin,mach_absolute_time(),__ATOMIC_RELEASE);
    nxQueue[0].event={0,0x100,0,NxTrace::Base,NxTrace::Count};
    __atomic_store_n(&nxQueue[0].ready,1u,__ATOMIC_RELEASE);
    nx26_diag_lane(0,0xf0);''')
    s = swap(s,'    else __atomic_store_n(&nxStopped,1u,__ATOMIC_RELEASE);',
             '    else { __atomic_store_n(&nxStopped,1u,__ATOMIC_RELEASE); nx26_diag_lane(0,0xe1); }')
    s = swap(s,'    if (!nx10_blank()) {','    if (!nx10_blank()) {\n        nx26_diag_lane(0,0xe2);')
    s = swap(s,'    uint64_t last=0;', '    uint64_t last=0,nextSample=0;')
    s = swap(s,'        const bool closing=now>=295000000ULL;', '''        if (now>=300000000ULL) break;
        const bool closing=now>=295000000ULL;
        if (now>=nextSample) {
            nxRamSample();
            nextSample=now+5000000ULL;
        }''')
    s = swap(s,'            if (!wrote || nxFrame.flags) break;', '''            if (!wrote) { nx26_diag_lane(0,0xe3); break; }
            if (nx6Slot==1) nx26_diag_lane(0,0xf1);
            if (nxFrame.flags) break;''')
    s = swap(s,'    x.event={nxTime(),code,error,a,b};',
             '    const uint64_t t=nxTime();\n    x.event={t>300000000ULL?300000000ULL:t,code,error,a,b};')
    p.write_text(s)
    p=d/'NX721JProgress26.inc'
    p.write_text(p.read_text()+'\n#include "NX721JDiagLanes26.inc"\n')
    if profile in ('RAM3', 'RAM4', 'RAM5', 'RAM6', 'RAM7', 'RAM8', 'RAM9', 'RAM10', 'RAM11', 'RAM12', 'RAM13', 'RAM14', 'RAM15', 'RAM16', 'RAM17', 'RAM18', 'RAM19', 'RAM20', 'RAM21', 'RAM22', 'RAM23', 'RAM24', 'RAM25', 'RAM26', 'RAM27', 'RAM28', 'RAM29', 'RAM30', 'RAM31', 'RAM32'):
        import resume_cow26
        resume_cow26.diagnostics(d)
        if profile in ('RAM5', 'RAM6', 'RAM7', 'RAM8', 'RAM9', 'RAM10', 'RAM11', 'RAM12', 'RAM13', 'RAM14', 'RAM15', 'RAM16', 'RAM17', 'RAM18', 'RAM19', 'RAM20', 'RAM21', 'RAM22', 'RAM23', 'RAM24', 'RAM25', 'RAM26', 'RAM27', 'RAM28', 'RAM29', 'RAM30', 'RAM31', 'RAM32'):
            import live_cdc26
            live_cdc26.headers(d)
            if profile in ('RAM10', 'RAM11', 'RAM12', 'RAM13', 'RAM14', 'RAM15', 'RAM16', 'RAM17', 'RAM18', 'RAM19', 'RAM20', 'RAM21', 'RAM22', 'RAM23', 'RAM24', 'RAM25', 'RAM26', 'RAM27', 'RAM28', 'RAM29', 'RAM30', 'RAM31', 'RAM32'):
                import desktop10
                desktop10.stage_headers(d)
                if profile in ('RAM13', 'RAM14', 'RAM15', 'RAM16', 'RAM17', 'RAM18', 'RAM19', 'RAM20', 'RAM21', 'RAM22', 'RAM23', 'RAM24', 'RAM25', 'RAM26', 'RAM27', 'RAM28', 'RAM29', 'RAM30', 'RAM31', 'RAM32'):
                    p=d/'NX721JTraceStore26.inc'
                    s=swap(p.read_text(),'extern "C" void nx6_start(void) {',
                           'extern "C" void nx13MountedGpu();\nextern "C" void nx6_start(void) {')
                    s=swap(s,'    nxUsbStart();','    nxUsbStart();\n    if(nxRamSelected())nx13MountedGpu();')
                    if profile in ('RAM17', 'RAM18', 'RAM19', 'RAM20', 'RAM21', 'RAM22', 'RAM23', 'RAM24', 'RAM25', 'RAM26', 'RAM27', 'RAM28', 'RAM29', 'RAM30', 'RAM31', 'RAM32'):
                        # Ordinary 5s thermal samples must not exhaust the
                        # 192 critical events. Warnings/errors retain priority.
                        s=swap(s,'(code>=0x19d && code<=0x1a1);',
                               '(code>=0x19d && code<=0x1a1) || (code==0x1e3 && !error);')
                    if profile in ('RAM18', 'RAM19', 'RAM20', 'RAM21', 'RAM22', 'RAM23', 'RAM24', 'RAM25', 'RAM26', 'RAM27', 'RAM28', 'RAM29', 'RAM30', 'RAM31', 'RAM32'):
                        import gpu_zap26
                        s=gpu_zap26.diagnostics(d,s)
                    if profile in ('RAM21', 'RAM22', 'RAM23', 'RAM24', 'RAM25', 'RAM26', 'RAM27', 'RAM28', 'RAM29', 'RAM30', 'RAM31', 'RAM32'):
                        import gpu_present26
                        s=gpu_present26.writer(s)
                    if profile in ('RAM23', 'RAM24', 'RAM25', 'RAM26', 'RAM27', 'RAM28', 'RAM29', 'RAM30', 'RAM31', 'RAM32'):
                        import gpu_snapshot26
                        gpu_snapshot26.stage(d)
                    if profile in ('RAM28', 'RAM29', 'RAM30', 'RAM31', 'RAM32'):
                        import native_display28
                        s=native_display28.cdc_headers(d,s)
                        if profile in ('RAM29', 'RAM30', 'RAM31', 'RAM32'):
                            import native_handoff29
                            native_handoff29.cdc(d)
                        if profile in ('RAM30', 'RAM31', 'RAM32'):
                            import native_scan30
                            s=native_scan30.cdc(d,s)
                        if profile in ('RAM31','RAM32'):
                            import native_checkpoint31
                            s=native_checkpoint31.store(d,s)
                        if profile=='RAM32':
                            import native_budget32
                            s=native_budget32.store(d,s)
                    p.write_text(s)


def add_services(text):
    return swap(text,'    extern void nx9_loader_point(unsigned);','''    else if (!strcmp(excpath,"/Applications/Setup.app/Setup")) nx6_service=8;
    else if (!strcmp(excpath,"/usr/libexec/mobileactivationd")) nx6_service=9;
    else if (!strcmp(excpath,"/System/Library/PrivateFrameworks/DataMigration.framework/XPCServices/com.apple.datamigrator.xpc/com.apple.datamigrator")) nx6_service=10;
    else if (!strcmp(excpath,"/Applications/PosterBoard.app/PosterBoard")) nx6_service=11;
    else if (!strcmp(excpath,"/usr/libexec/runningboardd")) nx6_service=12;
    else if (!strcmp(excpath,"/System/Library/PrivateFrameworks/PaperBoardUI.framework/XPCServices/SBRendererService.xpc/SBRendererService")) nx6_service=13;
    extern void nx9_loader_point(unsigned);''')


DECL = '''extern "C" void nx6_emit(unsigned,int,uint64_t,uint64_t);
extern "C" void nx26_diag_lane(unsigned,unsigned);
'''


def gpu(text):
    text=swap(text,'extern "C" void zorn26_boot_stage328(unsigned stage);',
              'extern "C" void zorn26_boot_stage328(unsigned stage);\n'+DECL)
    text=swap(text,'    zorn26_boot_stage328(0xbb);','    nx6_emit(0x187,0,120000,0);\n    nx26_diag_lane(2,0xbb);')
    text=swap(text,'    zorn26_boot_stage328(0xbc);','''    nx6_emit(0x188,0,submitted?1:0,0);
    nx26_diag_lane(2,submitted?0xbc:0xbe);''')
    mark='    printf("NX721J GPU preparation result input='
    text=swap(text,mark,'''    nx6_emit(0x189,(int)actual.preparationRaw,
        ((uint64_t)(uint32_t)actual.inputRaw<<32)|(uint32_t)actual.stage.phase,
        ((uint64_t)(uint32_t)actual.stage.clocksRaw<<32)|
        (actual.preparationReturned?2u:0u)|(actual.stage.xoCoreInitialized?1u:0u));
'''+mark)
    return text


def media(text):
    text=swap(text,'#include "ZornRetainedPackedSeed26.inc"',DECL+'#include "ZornRetainedPackedSeed26.inc"')
    text=swap(text,'  if (status) __atomic_fetch_add(&native_ram_block_failures, 1, __ATOMIC_RELAXED);',
              '''  if (status) {
    const uint64_t n=__atomic_add_fetch(&native_ram_block_failures,1,__ATOMIC_RELAXED);
    if (n<=8 || !(n&(n-1))) nx6_emit(0x181,(int)status,sparse.resident,(write?2u:0u)|(noMemory?1u:0u));
  }''')
    text=swap(text,'  native_ram_block_resident_bytes = sparse.resident;',
              '  __atomic_store_n(&native_ram_block_resident_bytes,sparse.resident,__ATOMIC_RELAXED);')
    return swap(text,'  native_ram_block_resident_bytes=isBig?big.resident:sparse.pages?sparse.resident:logical;',
                '  __atomic_store_n(&native_ram_block_resident_bytes,sparse.resident,__ATOMIC_RELAXED);')


def selection(text):
    return swap(text,'    __atomic_store_n(&zornIsolatedDataStage, static_cast<unsigned>(stage), __ATOMIC_RELEASE);',
                '''    const unsigned value=static_cast<unsigned>(stage);
    const unsigned prior=__atomic_exchange_n(&zornIsolatedDataStage,value,__ATOMIC_ACQ_REL);
    if (prior!=value) {
        nx6_emit(0x180,0,value,prior);
        nx26_diag_lane(1,0xa0+value);
    }''')


def check(result):
    record=json.loads((result/'objects.json').read_text())
    profile=record.get('ram_trace_profile',PROFILE)
    rel,absolute=window(profile)
    kernel=(result/'linked/kernel.macho').read_bytes()
    require(record['ram_trace_builder']==sha(Path(__file__))
            and (record['relative_lba'],record['absolute_lba'])==(rel,absolute)
            and b'nx721j-ram-log\0' in kernel and b'/Applications/Setup.app/Setup\0' in kernel,
            'Wrong isolated diagnostics')
    gpu_src=result/'gpu-start/NX721JGpuRootPlatform26.cpp'
    text=gpu_src.read_text()
    require('nx6_emit(0x189,' in text and 'nx26_diag_lane(2,submitted?' in text
            and 'zorn26_boot_stage328(0xbc)' not in text,'Missing dedicated GPU lane')
    if profile in ('RAM10', 'RAM11', 'RAM12', 'RAM13', 'RAM14', 'RAM15', 'RAM16', 'RAM17', 'RAM18', 'RAM19', 'RAM20', 'RAM21', 'RAM22', 'RAM23', 'RAM24', 'RAM25', 'RAM26', 'RAM27', 'RAM28', 'RAM29', 'RAM30', 'RAM31', 'RAM32'):
        import live_cdc26
        live_cdc26.check(result,record['trial_id'])
    return dict(profile=profile,relative_lba=rel,absolute_lba=absolute,blocks=COUNT,block_size=4096,
                trial_id=record['trial_id'],kernel_sha256=sha(result/'linked/kernel.macho'),
                trace_seconds=295,session_timeout=False,isolated_data=(profile not in ('RAM3', 'RAM4', 'RAM5', 'RAM6', 'RAM7', 'RAM8', 'RAM9', 'RAM10', 'RAM11', 'RAM12', 'RAM13', 'RAM14', 'RAM15', 'RAM16', 'RAM17', 'RAM18', 'RAM19', 'RAM20', 'RAM21', 'RAM22', 'RAM23', 'RAM24', 'RAM25', 'RAM26', 'RAM27', 'RAM28', 'RAM29', 'RAM30', 'RAM31', 'RAM32')),requires_empty_window=True,
                previous_traces_preserved_by_design=True,device_verified=False)
