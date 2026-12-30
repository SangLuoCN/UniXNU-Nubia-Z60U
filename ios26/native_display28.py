"""Board-scoped copies of K80 native display headers. No mutation of the reference or past packages."""
from pathlib import Path
import json,re
from firmware26 import require,sha
from capture26 import swap
import scanout_handoff26 as handoff
HERE=Path(__file__).resolve().parent
BASE=HERE.parents[2]
K80=BASE/'references/UniXNU-zorn'
KERNEL=BASE/'.local-build/nx26/kernel'

def logical():
    original=(KERNEL/'xnu-src/EXTERNAL_HEADERS/zorn26/ZornLogicalScanout480.h').read_text()
    a=original.index('inline uint32_t interpolate')
    b=original.index('// Rebuild a native-size',a)
    interpolate=original[a:b]
    a=original.index('inline uint32_t signature(')
    b=original.index('} // namespace ZornLogicalScanout480',a)
    signature=original[a:b]
    return '''// SPDX-License-Identifier: BSD-2-Clause-Patent
#pragma once
#include "NX721JDisplayGeometry28.h"
#include "ZornScanoutHandoff345.h"
namespace ZornLogicalScanout480 {
namespace N=NxDisplay28;
constexpr uint32_t Width=N::Width,Height=N::Height,StridePixels=N::LogicalPitch/4;
inline void seedFromNative(uint8_t *target,const uint8_t *previous) {
    auto *to=reinterpret_cast<volatile uint32_t *>(target);
    const auto *from=reinterpret_cast<const volatile uint32_t *>(previous);
    for(unsigned y=0;y<Height;y++)for(unsigned x=0;x<Width;x++)
        to[y*StridePixels+x]=from[N::nativeY(y)*(N::PhysicalPitch/4)+N::nativeX(x)];
}
'''+interpolate+'''
template<class ReadPixel>
inline void expandForRestoreWith(uint8_t *target,ReadPixel read) {
    auto *to=reinterpret_cast<volatile uint32_t *>(target);
    for(unsigned y=0;y<N::PanelHeight;y++){
        const auto py=N::phase(y,false),y0=py>>8,y1=y0+1<Height?y0+1:y0;
        for(unsigned x=0;x<N::PanelWidth;x++){
            const auto px=N::phase(x,true),x0=px>>8,x1=x0+1<Width?x0+1:x0;
            const auto upper=interpolate(read(y0,x0),read(y0,x1),px&255);
            const auto lower=interpolate(read(y1,x0),read(y1,x1),px&255);
            to[y*(N::PhysicalPitch/4)+x]=interpolate(upper,lower,py&255);
        }
    }
}
struct RestoreRows {uint32_t source[Width];uint32_t expanded[2][N::PanelWidth];};
template<class ReadPixel>
inline void expandForRestoreCached(uint8_t *target,ReadPixel read,RestoreRows &scratch) {
    const auto load=[&](unsigned y){
        for(unsigned x=0;x<Width;x++)scratch.source[x]=read(y,x);
        auto &out=scratch.expanded[y&1];
        for(unsigned x=0;x<N::PanelWidth;x++){
            const auto p=N::phase(x,true),a=p>>8,b=a+1<Width?a+1:a;
            out[x]=interpolate(scratch.source[a],scratch.source[b],p&255);
        }
    };
    auto *to=reinterpret_cast<volatile uint32_t *>(target);
    unsigned next=0;
    for(unsigned y=0;y<N::PanelHeight;y++){
        const auto p=N::phase(y,false),a=p>>8,b=a+1<Height?a+1:a;
        while(next<=b)load(next++);
        const auto *upper=scratch.expanded[a&1],*lower=scratch.expanded[b&1];
        for(unsigned x=0;x<N::PanelWidth;x++)
            to[y*(N::PhysicalPitch/4)+x]=interpolate(upper[x],lower[x],p&255);
    }
}
inline void expandForRestore(uint8_t *target,const uint8_t *logical) {
    const auto *from=reinterpret_cast<const volatile uint32_t *>(logical);
    expandForRestoreWith(target,[&](unsigned y,unsigned x){return from[y*StridePixels+x];});
}
'''+signature+'''
}
'''

def with_pitch_plan(text,pitch):
    return swap(text,'{base,size},{base+8,left},','{base,size},{base+8,left},{base+0x24,'+pitch+'},')


def command_transfer():
    text=(KERNEL/'nx-board-include/ZornDpuCommandTransfer339.h').read_text()
    return swap(text,'!validPair || stride != ZORN_SCANOUT_STRIDE || addr0 != address',
        '!validPair || (stride != ZORN_SCANOUT_STRIDE && stride != NX_SCANOUT_BACK_STRIDE) || addr0 != address')


def manual_present():
    text=(KERNEL/'nx-board-include/ZornK80ManualLive445.h').read_text()
    return swap(text,'''    Cmd::Timing timing{};
    Cmd::run(port, source, ZORN_SCANOUT_STRIDE, report,''','''    uint32_t firstPitch=0,secondPitch=0;
    if(!port.lease() || !port.readMdp(Cmd::Vig0Stride,firstPitch) ||
       !port.readMdp(Cmd::Vig1Stride,secondPitch) || (firstPitch&0xffff)!=(secondPitch&0xffff)){
        buffers.markUncertain();return false;
    }
    Cmd::Timing timing{};
    Cmd::run(port, source, firstPitch&0xffffu, report,''')


def qseed_round_trip():
    text=(KERNEL/'nx-board-include/ZornQseedRoundTrip.h').read_text()
    text=swap(text,'bool matches(Port &port, const Configuration &desired)',
        'bool matches(Port &port, const Configuration &desired, bool geometryOnly = false)')
    text=swap(text,'''        for (unsigned reg = 0; reg != ZornQseedScanout::PipeRegisters; ++reg)
            if (observed.pipes[pipe][reg].value != desired.pipes[pipe][reg].value) return false;''','''        for (unsigned reg = 0; reg != ZornQseedScanout::PipeRegisters; ++reg) {
            const auto offset=desired.pipes[pipe][reg].offset;
            // The strict default includes both strides. An active zero-copy
            // surface has its own validated pitch, so only that owner's
            // geometry guard may compare the other scaler registers alone.
            if(geometryOnly && (offset==0x5024 || offset==0x7024))continue;
            if (observed.pipes[pipe][reg].value != desired.pipes[pipe][reg].value) return false;
        }''')
    return text


def qseed():
    s=(KERNEL/'nx-board-include/ZornQseedScanout.h').read_text()
    s=swap(s,'SourceWidth = 1125, SourceHeight = 2436','SourceWidth = 1206, SourceHeight = 2622')
    s=swap(s,'PipeRegisters = 24','PipeRegisters = 25')
    start=s.index('    constexpr auto tile')
    end=s.index('    output = configuration;',start)
    # Reuse the reviewed NX dry-run plan with the same public K80 data types.
    t=(HERE/'NX721JQseed26.h').read_text()
    a=t.index('    constexpr auto unity')
    b=t.index('    output=config;',a)
    body=with_pitch_plan(t[a:b],'NX_SCANOUT_BACK_STRIDE')
    for x,y in [('Tile','(ZORN_SCANOUT_WIDTH/2)'),('PanelHeight','ZORN_SCANOUT_HEIGHT'),
                ('PanelPitch','ZORN_SCANOUT_STRIDE'),('Width','SourceWidth'),('Height','SourceHeight'),
                ('surface.valid()','(sourceBytes>=uint64_t(NX_SCANOUT_BACK_STRIDE)*SourceHeight)')]:
        body=re.sub(r'\b'+re.escape(x)+r'\b',lambda m:y,body)
    body=body.replace('surface.valid()','(sourceBytes>=uint64_t(NX_SCANOUT_BACK_STRIDE)*SourceHeight)')
    body=body.replace('Configuration config{};','Configuration configuration{};')
    body=body.replace('config.pipes','configuration.pipes')
    body=body.replace('0xe3940000','ZORN_SCANOUT_FRONT')
    body='''    constexpr uint32_t Step=(uint64_t(PhaseOne)*SourceHeight+ZORN_SCANOUT_HEIGHT/2)/ZORN_SCANOUT_HEIGHT;
    constexpr uint32_t Start=(SourceWidth/2)*PhaseOne-(ZORN_SCANOUT_WIDTH/2)*Step;
'''+body
    return s[:start]+body+s[end:]

def generated():
    live=BASE/'.local-build/nx26/gpu-live-20261230/live.dtb'
    spec=handoff.generate(live)
    smmu=(K80/'patches/gpu/ios26-perf-dvfs/ZornDpuSmmu26.h').read_text()
    for a,b in [('kSplashStart = 0xfc400000u','kSplashStart = 0xe3940000u'),
                ('kSplashEnd = 0xfef00000u','kSplashEnd = 0xe6440000u'),
                ('kScanoutBack = 0xfd800000u','kScanoutBack = 0xe4940000u'),
                ('kScanoutStride = 1440u * 4u','kScanoutStride = 4864u')]:
        smmu=swap(smmu,a,b)
    smmu=swap(smmu,'fb->fRowBytes == kScanoutStride','fb->fRowBytes == ZORN_SCANOUT_STRIDE')
    optical=(KERNEL/'xnu-src/EXTERNAL_HEADERS/zorn26/ZornOpticalPresentMarkers486.h').read_text()
    optical=swap(optical,'Rows[] = {200, 1134, 2168}','Rows[] = {200, 1200, 2200}')
    post=(KERNEL/'nx-board-include/ZornPostAutoRefresh479.h').read_text()
    post=swap(post,'end - begin < durationUs - 10000 || end >= 300000000',
                   'end - begin < durationUs - 10000')
    result={'ZornDpuCommandTransfer339.h':command_transfer(),'ZornK80ManualLive445.h':manual_present(),'ZornQseedRoundTrip.h':qseed_round_trip(),'ZornPostAutoRefresh479.h':post,'ZornOpticalPresentMarkers486.h':optical,'ZornScanoutHandoff345.h':spec,'NX721JDisplayGeometry28.h':(HERE/'NX721JDisplayGeometry28.h').read_text(),
            'ZornLogicalScanout480.h':logical(),'ZornQseedScanout.h':qseed(),'ZornDpuSmmu26.h':smmu}
    import p0_26
    if p0_26.handoff_runtime():
        import native_handoff29
        result['ZornK80AutorefreshPeriod347.h']=native_handoff29.period(KERNEL)
        result['ZornDpuSmmu26.h']=native_handoff29.smmu(result['ZornDpuSmmu26.h'])
    if p0_26.retained_checkpoint():
        import native_checkpoint31
        result['ZornDpuSmmu26.h']=native_checkpoint31.smmu(result['ZornDpuSmmu26.h'])
    return result


def stage(out):
    out.mkdir(parents=True,exist_ok=True)
    files=generated()
    for n,s in files.items():(out/n).write_text(s)
    roots=[KERNEL/'nx-board-include',KERNEL/'xnu-src/EXTERNAL_HEADERS/zorn26',
           K80/'native/ios26/board',K80/'patches/gpu/ios26-perf-dvfs']
    mappings=[]
    for directory in roots:
        for n in files:
            for p in directory.rglob(n):
                if not p.is_file():continue
                mappings.append(dict(type='file',name=str(p.resolve()),**{'external-contents':str((out/n).resolve())}))
    # Include the local source path as a quote target as well as VFS aliases.
    for n in files:mappings.append(dict(type='file',name=str((out/n).resolve()),**{'external-contents':str((out/n).resolve())}))
    overlay=out/'headers.vfs.json'
    overlay.write_text(json.dumps(dict(version=0,**{'use-external-names':False,'roots':mappings}),indent=2)+'\n')
    (out/'manifest.json').write_text(json.dumps(dict(reference=handoff.sha(K80/'native/ios26/board/include/ZornScanoutHandoff345.h'),
        files={n:sha(out/n) for n in files},originals=[m['name'] for m in mappings]),indent=2)+'\n')
    return overlay

if __name__=='__main__':
    import sys
    print(stage(Path(sys.argv[1]).resolve()))


def framebuffer(text):
    text=swap(text,'struct RowJob {','struct RowJob {\n    uint32_t targetPitch=0,targetWidth=0,targetHeight=0;')
    text=swap(text,'(uint32_t) y >= fPanelHeight','(uint32_t) y >= job->targetHeight')
    text=swap(text,'job->target + (size_t) y * fRowBytes','job->target + (size_t) y * job->targetPitch')
    text=swap(text,'\tjob.target = target;','''    job.targetPitch=logical?NxDisplay28::LogicalPitch:fRowBytes;
    job.targetWidth=logical?fWidth:fPanelWidth;
    job.targetHeight=logical?fHeight:fPanelHeight;
\tjob.target = target;''')
    for a,b in [
        ('IONewZero(uint32_t, fPanelWidth)','IONewZero(uint32_t, (fPanelWidth>fWidth?fPanelWidth:fWidth))'),
        ('IONewZero(uint16_t, fPanelWidth)','IONewZero(uint16_t, (fPanelWidth>fWidth?fPanelWidth:fWidth))'),
        ('IONew(int64_t, fPanelHeight)','IONew(int64_t, (fPanelHeight>fHeight?fPanelHeight:fHeight))'),
        ('IODelete(fZornRowOffsets383, int64_t, fPanelHeight)','IODelete(fZornRowOffsets383, int64_t, (fPanelHeight>fHeight?fPanelHeight:fHeight))')]:
        text=swap(text,a,b)
    # Every native-physical qualification keeps the actual NX geometry.
    text=text.replace('vinfo.v_width == 1440 && vinfo.v_height == 3200','vinfo.v_width == 1116 && vinfo.v_height == 2480')
    text=text.replace('uint64_t(3200)*ZORN_SCANOUT_STRIDE','uint64_t(2480)*ZORN_SCANOUT_STRIDE')
    text=text.replace('fPanelWidth == 1440 && fPanelHeight == 3200','fPanelWidth == 1116 && fPanelHeight == 2480')
    text=text.replace('fRowBytes == 5760','fRowBytes == 4464')
    text=swap(text,'#include "ZornLogicalScanout480.h"','#include "ZornLogicalScanout480.h"\n#include "NX721JDisplayGeometry28.h"')
    # Separate logical and physical framebuffer extents when removing layer 0.
    old='for (size_t i = 0, n = (size_t)(fRowBytes / 4) * fPanelHeight; i < n; i++)'
    if old in text:
        text=swap(text,old,'for (size_t i = 0, n = logical ? size_t(NxDisplay28::LogicalPitch/4)*fHeight : size_t(fRowBytes/4)*fPanelHeight; i < n; i++)')
    else:
        begin=text.index('/* the bottom layer taken away')
        block=text[begin:text.index('memcpy(src, swap',begin)]
        require('fRowBytes' in block and 'presentHeight' in block,'Unknown framebuffer clear')
        block=swap(block,'fRowBytes','(logical?NxDisplay28::LogicalPitch:fRowBytes)')
        end=text.index('memcpy(src, swap',begin)
        text=text[:begin]+block+text[end:]
    return text

def scene(text):
    # Preserve each existing call and its refusal paths. Change the board
    # identity comparison and all reviewed physical/logical geometry constants.
    text=swap(text,'constexpr char expected[]="xiaomi,zorn";','constexpr char expected[]="zte,nx721j";')
    text=text.replace('nativeK80','nativeNX721J')
    text=text.replace('0xfc400000','0xe3940000').replace('0xfef00000','0xe6440000')
    for old,new in [('1440','1116'),('3200','2480'),('1125','1206'),('2436','2622'),('5760','4464')]:
        text=re.sub(r'\b'+old+r'\b',new,text)
    text=swap(text,'boot.v_rowBytes < 1116 * 4','boot.v_rowBytes != 1116 * 4')
    text=swap(text,'        case 0x00: case 0x08:','''        case 0x24:
            if(value!=4464u && value!=4864u)return false;
            break;
        case 0x00: case 0x08:''')
    text=swap(text,'''                    uint32_t a0 = 0, a1 = 0;
                    return port.lease() && port.readMdp(T::Cmd::Vig0Source, a0) &&
                        port.readMdp(T::Cmd::Vig1Source, a1) && a0 == a1 &&
                        (a0 == ZORN_SCANOUT_BACK || zorn26_dpu_is_slot_iova(a0)) &&
                        ZornQseedRoundTrip::matches(port, scaledQseed);''','''                    uint32_t a0 = 0, a1 = 0, s0 = 0, s1 = 0;
                    if(!port.lease() || !port.readMdp(T::Cmd::Vig0Source,a0) ||
                       !port.readMdp(T::Cmd::Vig1Source,a1) || a0!=a1 ||
                       !port.readMdp(T::Cmd::Vig0Stride,s0) || !port.readMdp(T::Cmd::Vig1Stride,s1))return false;
                    s0&=0xffffu;s1&=0xffffu;
                    const bool pitch=s0==s1 && (a0==ZORN_SCANOUT_BACK ? s0==NX_SCANOUT_BACK_STRIDE :
                        zorn26_dpu_is_slot_iova(a0) && s0>=1206u*4 && !(s0&3) && s0<=(32u<<20)/2622u);
                    return pitch && ZornQseedRoundTrip::matches(port,scaledQseed,true);''')
    text=swap(text,'                    ZORN_SCANOUT_BACK, ZORN_SCANOUT_STRIDE);',
        '                    ZORN_SCANOUT_BACK, NX_SCANOUT_BACK_STRIDE);')

    text=swap(text,'''    if (!autonomous) {
        // In the one-shot boot leave 15 s for serial completion and recovery.''','''    if (autonomous) {
        // The ordinary path uses the separately qualified logical back map.
        // This inherited optical test would also write a logical frame to
        // the native-only front alias. Its smaller NX mapping is insufficient.
        __atomic_store_n(&zorn_dpu_qseed_state,28u,__ATOMIC_RELEASE);return;
    }
    if (!autonomous) {
        // In the one-shot boot leave 15 s for serial completion and recovery.''')
    # Existing K80 v478 consumer clears blend_cfg bit31 only after exact
    # 0xa0034401 verification. Keep that behavior with our new crop geometry.
    require('operation.value != 0xa0034401u' in text and 'operation.value &= ~(1u << 31)' in text,
            'Lost K80 QSEED mode correction')
    return text


def resources():
    text=(K80/'native/ios26/board/include/ZornDisplayRegisterResources324.inc').read_text()
    text=swap(text,'held[H::GopAddress] == 0xfc400000 && held[H::GopStride] == 5760',
        'held[H::GopAddress] == 0xe3940000 && held[H::GopStride] == 4464')
    text=swap(text,'    zorn26_capture_held_dpu335(state.platform, displayHeldTimingWords335);',
        '    zorn26_capture_held_dpu335(state.platform, displayHeldTimingWords335);\n    nx12ObserveHeld(state.platform);')
    return 'extern "C" void nx12ObserveHeld(IOService *);\n'+text


def operational_scene(text):
    text=scene(text)
    text=swap(text,'''        uint64_t activeDeadlineUs = clientMayOwn ?
            Sync401::BootLimitUs - 8000000 : deadlineNs / 1000;''','''        uint64_t activeDeadlineUs = clientMayOwn ?
            Sync401::BootLimitUs - 8000000 : deadlineNs / 1000;
        unsigned nxSeconds=1;
        const bool nxNormal=clientMayOwn &&
            PE_parse_boot_argn("zorn26_trial_seconds",&nxSeconds,sizeof(nxSeconds)) && nxSeconds==0;
        // K80 v572 manual-end semantics. Fault, lease, client and thermal
        // checks still terminate an unhealthy session.
        if(nxNormal)activeDeadlineUs=UINT64_MAX;''')
    text=swap(text,'''            if (stamp >= 290000000ULL) {
                ordinary.delayMs(1000);
                if (!ordinary.valid || !ownsFront()) break;
                continue;
            }
''','''''')
    return text


def prepare_sources(out):
    # The final driver must retain the existing framebuffer and same GPU owner.
    # This restores the reference display lease worker instead of treating a
    # read-only probe as a native display activation.
    (out/'NX721JDisplayResources12.inc').write_text(resources())
    text=telemetry_scene(operational_scene((KERNEL/'NX721JUiSceneService269.cpp').read_text()))
    import p0_26
    if p0_26.handoff_runtime():
        import native_handoff29
        text=native_handoff29.scene(text)
    (out/'NX721JNativeScene28.cpp').write_text(text)
    return stage(out/'display-native')


def telemetry_scene(text):
    header=(HERE/'NX721JDisplayRecord28.h').read_text()
    text=swap(text,'uint32_t autoCadence508[12]{};',header+'''
static NxDisplay28::Record nxCadence28;
extern "C" bool nx28ReadCadence(uint32_t *out){return nxCadence28.read(out);}
uint32_t autoCadence508[12]{};''')
    text=swap(text,'    const unsigned count = __atomic_load_n(&cadenceCount570, __ATOMIC_RELAXED);',
        '    nxCadence28.publish(sample);\n    const unsigned count = __atomic_load_n(&cadenceCount570, __ATOMIC_RELAXED);')
    # The record is used by recordCadence570 above, so publish its definition
    # before that function rather than changing the function or array layout.
    a=text.index(header)
    b=text.index('uint32_t autoCadence508[12]{};',a)
    definitions=text[a:b]
    text=text[:a]+text[b:]
    at=text.index('void recordCadence570(')
    text=text[:at]+definitions+text[at:]
    return text


def telemetry_framebuffer(text):
    text+='''
extern "C" volatile uint32_t zorn_dpu_qseed_state;
extern "C" void nx28ReadDisplayState(uint32_t *out) {
    out[0]=__atomic_load_n(&zorn_dpu_qseed_state,__ATOMIC_ACQUIRE);
    out[1]=__atomic_load_n(&zorn_dpu_smmu_state,__ATOMIC_ACQUIRE);
    for(unsigned i=0;i<8;i++)out[2+i]=__atomic_load_n(zorn_dpu_zc_stats+i,__ATOMIC_RELAXED);
    for(unsigned i=0;i<5;i++)out[10+i]=__atomic_load_n(zorn_swapwait_stats+i,__ATOMIC_RELAXED);
}
'''
    return text


def cdc_headers(d,store):
    (d/'NX721JLive5.h').write_text((HERE/'NX721JLive28.h').read_text())
    p=d/'NX721JCdc5.inc'
    s=swap(p.read_text(),'extern "C" void nx23ReadFrames(uint32_t *);','''extern "C" void nx23ReadFrames(uint32_t *);
extern "C" void nx28ReadDisplayState(uint32_t *);
extern "C" bool nx28ReadCadence(uint32_t *);''')
    s=swap(s,'        nxUsbPush(0x205,0,swaps,writes);','''        nxUsbPush(0x205,0,swaps,writes);
        uint32_t state[15]{},cadence[9]{};
        nx28ReadDisplayState(state);
        nx6_emit(0x220,0,(uint64_t(state[0])<<32)|state[1],(uint64_t(state[2])<<32)|state[3]);
        nx6_emit(0x221,0,(uint64_t(state[10])<<32)|state[11],(uint64_t(state[12])<<32)|state[14]);
        nx6_emit(0x226,0,(uint64_t(state[4])<<32)|state[5],(uint64_t(state[6])<<32)|state[7]);
        nx6_emit(0x227,0,(uint64_t(state[8])<<32)|state[9],state[13]);
        if(nx28ReadCadence(cadence)){
            nx6_emit(0x222,0,(uint64_t(cadence[1])<<32)|cadence[2],(uint64_t(cadence[3])<<32)|cadence[4]);
            nx6_emit(0x223,0,(uint64_t(cadence[0])<<32)|cadence[8],(uint64_t(cadence[6])<<32)|cadence[7]);
        }
        uint64_t uptimeNs=0;
        absolutetime_to_nanoseconds(mach_absolute_time(),&uptimeNs);
        nx6_emit(0x224,0,uptimeNs/1000,nxTime());''')
    p.write_text(s)
    p=d/'NX721JTraceStore26.inc';s=store
    s=swap(s,'(code==0x1e3 && !error);','(code==0x1e3 && !error) || (code>=0x220 && code<=0x224) || (code>=0x226 && code<=0x227);')
    s=swap(s,'6192+1152+832+1','6600+1800+832+1')
    s=swap(s,'periodic?1152:key?384:832','periodic?1800:key?512:832')
    s=swap(s,'>6192)', '>6600)')
    p.write_text(s)
    p=d/'NX721JTrace26.h';p.write_text(swap(p.read_text(),'MaxEvents = 8192','MaxEvents = 10240'))
    return s


def verify_headers(folder):
    values=generated()
    require(set(p.name for p in folder.glob('*.h'))==set(values),'Unexpected native header set')
    for n,text in values.items():require((folder/n).read_text()==text,'Native display header drift '+n)
    overlay=json.loads((folder/'headers.vfs.json').read_bytes())
    require(overlay.get('version')==0 and overlay.get('use-external-names') is False,'Native overlay format')
    roots=[KERNEL/'nx-board-include',KERNEL/'xnu-src/EXTERNAL_HEADERS/zorn26',
           K80/'native/ios26/board',K80/'patches/gpu/ios26-perf-dvfs']
    expected=[]
    for directory in roots:
        for n in values:
            expected.extend(str(p.resolve()) for p in directory.rglob(n) if p.is_file())
    expected.extend(str((folder/n).resolve()) for n in values)
    require([m['name'] for m in overlay['roots']]==expected,'Missing or unexpected native VFS alias')
    for m in overlay['roots']:
        source=Path(m['name']);external=Path(m['external-contents'])
        require(m['type']=='file' and external==folder.resolve()/source.name and source.name in values,
                'Unknown native overlay target')
    return {n:sha(folder/n) for n in values}
