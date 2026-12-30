"""Produce matching, board-scoped firmware and XNU scanout contracts from K80 v345."""
from pathlib import Path
import struct
from firmware26 import sha,require
import gpu_topology26 as topology
from capture26 import swap

BASE=Path(__file__).resolve().parents[3]
K80=BASE/'references/UniXNU-zorn'
DRIVER=K80/'patches/ios26-from-scratch/uefi/darwinboot26/DarwinBootPkg/Driver'
HEADER='ZornScanoutHandoff345.h'
FRONT=0xe3940000
END=FRONT+0x2b00000
BACK=FRONT+0x1000000
PANEL_PITCH=4464
LOGICAL_PITCH=4864
LOGICAL_BYTES=(LOGICAL_PITCH*2622+16383)&~16383
PROPERTY='nx721j,scanout-reservation'


def qualify(live):
    require(sha(live)==topology.LIVE_SHA,'Unknown FDT')
    n=topology.parse_fdt(live.read_bytes())
    splash=n['/reserved-memory/splash_region']
    require(splash['label']==b'cont_splash_region\0' and
            topology.cells(splash['reg'])==[0,FRONT,0,END-FRONT],'Wrong splash reservation')
    require(not (FRONT|END|BACK|LOGICAL_BYTES)&16383 and FRONT+PANEL_PITCH*2480<=BACK and
            LOGICAL_PITCH>=1206*4 and BACK+LOGICAL_BYTES<=END,'Overlapping or unaligned framebuffer')
    # The candidate must still pass GCD, EFI and XNU page-by-page validation.
    # A Recovery layout on its own cannot authorize any buffer access.
    return dict(front=FRONT,back_candidate=BACK,limit=END,device_pitch=PANEL_PITCH,
                logical_pitch=LOGICAL_PITCH,back_bytes=LOGICAL_BYTES,
                firmware_confirmed=False,access_granted=False)


def generate(live):
    qualify(live)
    s=(DRIVER/HEADER).read_text()
    require(s==(K80/'native/ios26/board/include'/HEADER).read_text(),'Different handoff declarations')
    for before,after in [('zorn,scanout-reservation',PROPERTY),('0x3146535a','0x3146584e'),('ZSF1','NXF1'),
                         ('0xfc400000',hex(FRONT)),('0xfd800000',hex(BACK)),('0xfef00000',hex(END)),
                         ('WIDTH 1440','WIDTH 1116'),('HEIGHT 3200','HEIGHT 2480'),
                         ('#define ZORN_SCANOUT_BYTES (ZORN_SCANOUT_STRIDE * ZORN_SCANOUT_HEIGHT)',
                          '''#define NX_SCANOUT_BACK_STRIDE 4864
#define NX_SCANOUT_LOGICAL_WIDTH 1206
#define NX_SCANOUT_LOGICAL_HEIGHT 2622
#define ZORN_SCANOUT_BYTES ((NX_SCANOUT_BACK_STRIDE * NX_SCANOUT_LOGICAL_HEIGHT + 16383) & ~16383)
#if NX_SCANOUT_BACK_STRIDE < NX_SCANOUT_LOGICAL_WIDTH * 4
#error short logical scanout pitch
#endif'''),
                         ('#define ZORN_SCANOUT_WORDS 8','#define ZORN_SCANOUT_WORDS 11'),
                         ('    zorn_scanout_write(data, 7, reserved ? ZORN_SCANOUT_HEIGHT : 0);',
                          '''    zorn_scanout_write(data, 7, reserved ? ZORN_SCANOUT_HEIGHT : 0);
    zorn_scanout_write(data, 8, reserved ? NX_SCANOUT_BACK_STRIDE : 0);
    zorn_scanout_write(data, 9, reserved ? NX_SCANOUT_LOGICAL_WIDTH : 0);
    zorn_scanout_write(data,10, reserved ? NX_SCANOUT_LOGICAL_HEIGHT : 0);''')]:
        s=swap(s,before,after)
    return s


def stage(driver,consumer,live):
    text=generate(live)
    require((driver/HEADER).read_bytes()==(DRIVER/HEADER).read_bytes(),'Unexpected firmware header')
    require((driver/'ZornScanoutWitness345.h').read_bytes()==(DRIVER/'ZornScanoutWitness345.h').read_bytes(),
            'Unknown witness implementation')
    (driver/HEADER).write_text(text)
    (consumer/HEADER).write_text(text)


def reserve(chosen):
    require(PROPERTY not in chosen and 'zorn,scanout-reservation' not in chosen,'Conflicting scanout witnesses')
    chosen[PROPERTY]=bytes(11*4)


def verify_build(ws,arch):
    """Check actual loader, staged source and XNU consumer before packaging."""
    import tempfile,shutil
    from trial_firmware26 import diagnostics
    live=BASE/'.local-build/nx26/gpu-live-20261230/live.dtb'
    staged=ws/'core/drivers/DarwinBoot/DarwinBootPkg/Driver'
    consumer=ws/'core/nx-scanout'/HEADER
    require(consumer.read_text()==generate(live) and sha(staged/HEADER)==sha(consumer),
            'NX display handoff drift')
    with tempfile.TemporaryDirectory() as td:
        expected=Path(td)/'Driver'
        shutil.copytree(DRIVER,expected)
        diagnostics(expected,'R10')
        (expected/HEADER).write_text(generate(live))
        for p in expected.iterdir():
            if p.is_file():require(sha(staged/p.name)==sha(p),'Loader source drift '+p.name)
    binary=(arch/'AARCH64/DarwinBoot.efi').read_bytes()
    require(PROPERTY.encode()+b'\0' in binary and b'zorn,scanout-reservation\0' not in binary,
            'NX handoff key not present in EFI')
    require('NX R10:'.encode('utf-16-le') in binary,'R10 diagnostics missing')
    return dict(qualify(live),header_sha256=sha(consumer),efi_sha256=sha(arch/'AARCH64/DarwinBoot.efi'))


def kernel_probe(text):
    # Isolate NX definitions from the unmodified K80 command/bench headers.
    # No writer, fetch programming, or ownership is requested by this probe.
    spec=generate(BASE/'.local-build/nx26/gpu-live-20261230/live.dtb')
    alias=(K80/'native/ios26/board/include/ZornScanoutAlias345.h').read_text()
    alias=swap(alias,'#pragma once','')
    alias=swap(alias,'#include "ZornScanoutHandoff345.h"',spec)
    for a,b in [('ZORN_SCANOUT_','NX22_SCANOUT_'),('ZornScanout','Nx22Scanout'),
                ('zorn_scanout_','nx22_scanout_')]:
        alias=alias.replace(a,b)
    alias=swap(alias,'if (attributes == cache && start &&',
               '''if ((map->getMapOptions() & kIOMapReadOnly) && !writer &&
            map->getPhysicalAddress() == NX22_SCANOUT_BACK && attributes == cache && start &&''')
    alias=swap(alias,'    if (writer && *writer) return;', '    if (writer) return;')
    # This XNU unit uses owning OSSharedPtr results. Let the two scoped
    # handles release on every return, without the raw-pointer release calls.
    alias=swap(alias,'auto *descriptor =','OSSharedPtr<IOMemoryDescriptor> descriptor =')
    alias=swap(alias,'auto *map =','OSSharedPtr<IOMemoryMap> map =')
    require(alias.count('descriptor->release();')==2,'Descriptor ownership change')
    alias=alias.replace('descriptor->release();','')
    alias=swap(alias,'if (writer && out[Status] == Nx22ScanoutAliasVerified) *writer = map;\n        else map->release();','')
    # The K80 observer uses a reference to the expected hardware controller.
    # Recheck the handoff inside our leased path after the two live VIG samples.
    text=swap(text,'static void nx11StreamRoute() {','static bool nx11StreamRoute() {')
    a=text.index('static bool nx11StreamRoute() {')
    b=text.index('\n}',a)
    route=text[a:b]
    require(route.count('return;')==2,'NX stream census changed')
    text=text[:a]+route.replace('return;','return false;')+'''
    return result==Result::Confirmed && route.slot==3 && route.bank==3 &&
        route.smr==0x80021c00u && route.s2cr==3;
'''+text[b:]
    text=swap(text,'    nx11StreamRoute();','    const bool inheritedRoute=nx11StreamRoute();')
    pos=text.index('            nx6_emit(0x1e1,matches?0:1,')
    end=text.index(';',pos)+1
    text=text[:end]+'''
            namespace Alias=Nx22ScanoutAlias345;
            static_assert(NX22_SCANOUT_STRIDE==NxQseed26::PanelPitch &&
                          NX_SCANOUT_BACK_STRIDE==modelPitch &&
                          NX_SCANOUT_LOGICAL_WIDTH==NxQseed26::Width &&
                          NX_SCANOUT_LOGICAL_HEIGHT==NxQseed26::Height);
            uint32_t audit[Alias::Words]{},cacheOption=0;
            if(matches && inheritedRoute && front==NX22_SCANOUT_FRONT &&
               stride==NX22_SCANOUT_STRIDE && ml_get_interrupts_enabled() && active()){
                Alias::observe(audit,nullptr,&cacheOption);
            }
            nx6_emit(0x20d,int(audit[Alias::Status]),nx11Pair(audit[Alias::FirmwareStatus],audit[Alias::PageBytes]),
                     nx11Pair(audit[Alias::VerifiedPages],cacheOption));
            nx6_emit(0x20e,0,nx11Pair(audit[Alias::PhysicalBase],audit[Alias::Extent]),
                     nx11Pair(front,stride));
'''+text[end:]
    anchor='extern "C" void zorn26_boot_stage328(unsigned stage);'
    return swap(text,anchor,alias+'\n'+anchor)
