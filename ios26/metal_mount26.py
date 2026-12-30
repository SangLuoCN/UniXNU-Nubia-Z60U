"""Explicit NX721J NativeMetal RAM mount repair. No GPU activation or root writes."""
import json
import shutil
from pathlib import Path
import capture10
import migration26
from firmware26 import require, sha
HERE=Path(__file__).resolve().parent
HEADERS=('NX721JMetalMount26.inc','NX721JMetalPolicy26.h')
BASE_SHA='70d950942f446ff5b32d82554f11ecdc5e5ef70a76af8cdb24ce0617f594db4c'


def compile_trace(kernel,dest,report, *, buddy=None, isolated=False, ram_trace=False,k80_identity=False):
    require(sha(kernel/'xnu-src/EXTERNAL_HEADERS/zorn26/ZornMetalMount26.inc')==BASE_SHA,
            'NativeMetal mount baseline drift')
    ref=kernel.parents[2]/'references/UniXNU-zorn'
    baseline_data=migration26.check_reference(ref)
    if buddy:
        import buddy26
        header, _ = buddy26.generate(ref, buddy)
        (report / buddy26.HEADER).write_text(header)
        shutil.copyfile(HERE / buddy26.POLICY, report / buddy26.POLICY)
    original_headers,original_change=capture10.headers,capture10.change
    def headers(directory):
        original_headers(directory)
        if buddy:
            for name in (buddy26.HEADER, buddy26.POLICY):
                shutil.copyfile(report / name, directory / name)
        for name in (*migration26.HEADERS,*HEADERS):shutil.copyfile(HERE/name,directory/name)
    def changed(name,text):
        text=original_change(name,text)
        if name=='kern_exec':
            text=migration26.change(text)
            if ram_trace and not isolated:
                import resume_cow26
                text=resume_cow26.exec_source(text)
            if isolated:
                import setup_ram26
                text=setup_ram26.isolate_launch(text,ram_trace=ram_trace)
            if buddy:
                text=capture10.swap(text, '#include "NX721JMigration26.inc"',
                                    '#define NX26_BUDDY_PROFILE 1\n#include "NX721JMigration26.inc"')
            text=capture10.swap(text,'#include "ZornMetalMount26.inc"','#include "NX721JMetalMount26.inc"')
        return text
    capture10.headers,capture10.change=headers,changed
    try:capture10.compile_trace(kernel,dest,report,isolated=isolated,ram_trace=ram_trace,k80_identity=k80_identity)
    finally:capture10.headers,capture10.change=original_headers,original_change
    unit=json.loads((report/'objects.json').read_text())['kern_exec']
    for name in (*migration26.HEADERS,*HEADERS):shutil.copyfile(HERE/name,report/name)
    record=dict(builder=sha(Path(migration26.__file__)),headers={n:sha(HERE/n) for n in migration26.HEADERS},
                baseline_object=unit['baseline'],baseline_source=unit['source'],recipe=unit['recipe'],
                edited_source=unit['edited_source'],object=unit['diagnostic'],reference_data=baseline_data,
                profile='K80-23G90-post-SystemAppMigrator',preserves_first_install=True,
                skips_remaining_hardware_migrations=True,does_not_qualify_hardware_services=True,
                original_exec_baseline_recompiled_byte_exact=True)
    (report/'migration-resume.json').write_text(json.dumps(record,indent=2)+'\n')
    record=dict(builder=sha(Path(__file__)),headers={n:sha(HERE/n) for n in HEADERS},
                baseline_mount=BASE_SHA,object=unit['diagnostic'],
                existing_target='direct bundle bind',missing_target='read-only union Extensions view',
                root_image_modified=False,route3_turnip_required=False,
                all_embedded_assets_read_back=True,gpu_activation=False,hardware_validated=False)
    (report/'metal-mount.json').write_text(json.dumps(record,indent=2)+'\n')
    print('PASS NativeMetal mount repair compiled; CPU/GPU configuration unchanged',flush=True)


def check_kernel(base,result):
    r=json.loads((result/'metal-mount.json').read_text())
    require(r['builder']==sha(Path(__file__)) and r['baseline_mount']==BASE_SHA and
            r['headers']=={n:sha(HERE/n) for n in HEADERS} and
            r['object']==json.loads((result/'objects.json').read_text())['kern_exec']['diagnostic'] and
            r['kernel_sha256']==sha(result/'linked/kernel.macho'),'Metal mount receipt drift')
    for n in HEADERS:require(sha(result/n)==sha(HERE/n),'Metal mount retained source drift')
    require(b'NX721J METAL asset-readback=' in (result/'linked/kernel.macho').read_bytes(),
            'Missing NativeMetal readback implementation')
    return r
