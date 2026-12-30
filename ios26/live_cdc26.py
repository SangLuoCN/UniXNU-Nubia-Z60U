"""NX721J RAM10. Rebuild the K80 CDC transport against its pinned baseline."""
import p0_26
import usb_route7 as usb_route6
import json, shutil, tempfile, runpy
from pathlib import Path
from firmware26 import require,sha
from capture26 import swap

HERE=Path(__file__).resolve().parent
BASE=HERE.parents[2]
KERNEL=BASE/'.local-build/nx26/kernel'
REF=BASE/'references/UniXNU-zorn'
CDC=REF/'native/ios26/board/ZornUsbCdc26.c'
UNIT='1397-ZornUsbCdc26.o'
SLOT=Path('board-objs')/UNIT
HEADERS=('NX721JUsbAttach6.inc','NX721JUsbDomain6.h','NX721JUsbSelect6.h','NX721JLive5.h','NX721JCdc5.inc','ZornUsbCdcProbe26.h')


def headers(d):
    for name in HEADERS:
        if name=='NX721JUsbSelect6.h':
            (d/name).write_text(usb_route6.selector())
            continue
        parent=KERNEL/'nx-board-include' if name.startswith('Zorn') else HERE
        shutil.copyfile(parent/name,d/name)
    p=d/'NX721JTraceStore26.inc'
    s=swap(p.read_text(),'#include "NX721JRamTrace26.inc"',
           '#include "NX721JRamTrace26.inc"\n#include "NX721JCdc5.inc"')
    s=swap(s,'    if (__atomic_load_n(&nxStopped,__ATOMIC_ACQUIRE)) return;',
           '''    nxUsbPush(code,error,a,b);
    if (__atomic_load_n(&nxStopped,__ATOMIC_ACQUIRE)) return;''')
    s=swap(s,'    nxCowMonitor();','''    nxUsbPush(0x100,0,NxTrace::Base,NxTrace::Count);
    nxCowMonitor();
    nxUsbStart();''')
    # Separate periodic, critical and noisy producers. 6000+1152+832+192 < 8192.
    i=s.index('    static unsigned files, other;')
    j=s.index('        __atomic_fetch_add(&nxDropped',i)
    s=s[:i]+'''    static unsigned files, samples, other, critical;
    const bool periodic=(code>=0x182 && code<=0x185) || (code>=0x192 && code<=0x19a) ||
                        (code>=0x19d && code<=0x1a1);
    const bool key=code<0x100 || (code>=0x118 && code<=0x11a) ||
                   (code>=0x180 && !periodic);
    const unsigned limit=code==0x124?6000:periodic?1152:key?192:832;
    unsigned *bucket=code==0x124?&files:periodic?&samples:key?&critical:&other;
    if (__atomic_add_fetch(bucket,1u,__ATOMIC_RELAXED)>limit) {
'''+s[j:]
    p.write_text(s)


def sources(tid):
    serial=('NX'+p0_26.PROFILE.get()[3:])+tid.upper()
    s=swap(CDC.read_text(),'"Redmi K80 XNU CDC","ZORN26BEB8462C4CA5"',
           '"NX721J '+p0_26.PROFILE.get()+' CDC","'+serial+'"')
    s=swap(s,'extern unsigned zorn26_cdc_interval262(void *);',
            'extern void nx5_cdc_tick(unsigned,unsigned,unsigned);')
    s=swap(s,'next?285:120','next?1800:120')
    s=swap(s,'stream.frames<240','stream.frames<ZornCdcFrames201')
    s=swap(s,'next?zorn26_cdc_interval262(context):3','next?1u:3u')
    # Only emit typed RAM5 events, never mix legacy panic/screenshot data.
    s=swap(s,'__atomic_store_n(&cdcReady230,!failed && u.progress_mode,__ATOMIC_RELEASE);',
           '__atomic_store_n(&cdcReady230,0u,__ATOMIC_RELEASE);')
    a=s.index('            const bool panic_log_ready239')
    b=s.index('            if(failed)break;',a)
    s=s[:a]+'''            cdc_owner_leave230();
            if (next) nx5_cdc_tick((u.configured?1u:0u)|(u.dtr?2u:0u)|(failed?4u:0u),u.events,u.setups);
'''+s[b:]
    h=(KERNEL/'nx-board-include/ZornCdcStream201.h').read_text()
    h=swap(h,'ZornCdcFrames201 = 240','ZornCdcFrames201 = 1850')
    h=swap(h,'737280u-s->total','5683200u-s->total')
    s=swap(s,'static void transmit(void)', '''#include "NX721JCdcReady10.h"
static Nx10Dtr nx10Dtr;
static void transmit(void)''')
    s=swap(s,'    if (!u.configured || !u.dtr || u.failed || u.phase != SETUP_PHASE) return;', '''    uint64_t nowNs=0;
    absolutetime_to_nanoseconds(mach_absolute_time(),&nowNs);
    const bool settled=nx10_dtr_ready(&nx10Dtr,u.configured,u.dtr,nowNs,750000000ULL);
    if (!u.configured || !u.dtr || u.failed || u.phase != SETUP_PHASE) return;''')
    s=swap(s,'    if (u.busy[3] || u.completed >= u.length) return;',
           '    if (!settled || u.busy[3] || u.completed >= u.length) return;')
    s=swap(s,'    u.configured=false; u.dtr=false; u.notify=false;',
           '    u.configured=false; u.dtr=false; u.notify=false;')
    s=swap(s,'u.dtr=(value&1)!=0;u.notify=true;', 'u.dtr=(value&1)!=0;u.notify=true; if (!u.dtr)nx10Dtr.high=false;')
    s=swap(s,'static Nx10Dtr nx10Dtr;','')
    s=swap(s,'#include "NX721JCdcReady10.h"','')
    s='#include "NX721JCdcReady10.h"\nstatic Nx10Dtr nx10Dtr;\n'+s
    return {'NX721JCdcReady10.h':(HERE/'NX721JCdcReady10.h').read_text(),'NX721JUsbCdc5.c':usb_route6.driver(s),'ZornCdcStream201.h':h,'ZornCdcLate270.h':(KERNEL/'nx-board-include/ZornCdcLate270.h').read_text()}


def compile_usb(kernel,dest,report):
    import target_assets26
    tid=json.loads((report/'objects.json').read_text())['trial_id']
    paths=report/'usb5'
    paths.mkdir()
    for name,body in sources(tid).items():(paths/name).write_text(body)
    script=runpy.run_path(str(REF/'scripts/build-zorn-ios26-kernel.py'))
    unit,=[u for u in json.loads((kernel/'nx-board-compile.json').read_text())['units'] if u['output']==UNIT]
    original=kernel/SLOT
    target=dest/SLOT
    require(sha(original)==sha(target) and not original.samefile(target),'CDC output must be private')
    cache=BASE/'references/UniXNU-Nubia-Z60U/out/nx721j-23g90/sources/hakios-arm64e-dada'
    gpu=target_assets26.select(REF,kernel.parent)/'gpu'
    with tempfile.TemporaryDirectory(dir=report) as tmp:
        b=Path(tmp)
        for sub in ('obj26','xnu-src','kernel-support'):
            (b/sub).symlink_to(kernel/sub,target_is_directory=True)
        stage=script['stage_board']
        manifest=b/'board.json'
        stage.__globals__['BOARD_MANIFEST']=manifest
        for variant in (unit,dict(unit,source=str(paths/'NX721JUsbCdc5.c'))):
            manifest.write_text(json.dumps({'units':[variant]}))
            (b/SLOT).unlink(missing_ok=True)
            stage({'hakios':cache},b,kernel.parent/'UniXNU',script['detect_sdk'](None),1,gpu,
                  gen_dev_dir=kernel/'nx-headers')
            if variant is unit:require(sha(b/SLOT)==sha(original),'CDC baseline drift')
            else:shutil.copyfile(b/SLOT,target)
    proof=dict(board=usb_route6.facts(),route_builder=sha(Path(usb_route6.__file__)),usb_sid=64,usb_iova=0x90000000,
        max_mapped_bytes=12288,trial_id=tid,serial=('NX'+p0_26.PROFILE.get()[3:])+tid.upper(),baseline=sha(original),driver=sha(target),
        builder=sha(Path(__file__)),files={n:sha(paths/n) for n in sources(tid)},duration_seconds=1800,
        protocol='NXLIVE05',hardware_verified=False,legacy_gpu_cdc=False)
    (report/'usb5.json').write_text(json.dumps(proof,indent=2)+'\n')


def check(result,tid):
    rec=json.loads((result/'usb5.json').read_text())
    require(rec['board']==usb_route6.facts() and rec['route_builder']==sha(Path(usb_route6.__file__)) and rec['trial_id']==tid and rec['builder']==sha(Path(__file__)) and
            rec['driver']!=rec['baseline']==sha(KERNEL/SLOT),'USB5 build mismatch')
    for name,body in sources(tid).items():
        f=result/'usb5'/name
        require(f.read_text()==body and sha(f)==rec['files'][name],'USB source drift '+name)
    raw=(result/'linked/kernel.macho').read_bytes()
    require(rec['serial']==('NX'+p0_26.PROFILE.get()[3:])+tid.upper() and rec['serial'].encode() in raw and
            ('NX721J '+p0_26.PROFILE.get()+' CDC').encode() in raw and b'ZORN26BEB8462C4CA5' not in raw,'USB identity mismatch')
    return rec
