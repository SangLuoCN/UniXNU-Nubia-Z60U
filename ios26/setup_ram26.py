"""K80 isolated migration media with the NX721J HFSX PID1 ABI and UniXNU setup seed."""
import ast
import hashlib
import inspect
import json
import runpy
import shutil
import subprocess
import tempfile
from pathlib import Path

from firmware26 import require, sha, revision
from unixnu_setup26 import BASE, K80, PATCH, CODEC, WORK, BUILD, VERSION, VOLUME, official
import sources
import timeout26

SELECTOR='zorn26_migration_ram_data=1'
PACKED='data-skip-setup-23G90.dbr'
OWNER='1230-ZornUfsOwner26.cpo'
DRIVER=K80/'native/ios26/storage/NativeRamBlock.cpp'
KERNEL=BASE/'.local-build/nx26/kernel'
PREP=K80.parent/'UniXNU-Nubia-Z60U/out/nx721j-23g90/sources'
MARKER=b'NX721J UNIXNU isolated 23G90'
SEED_SHA='bb8cf4d58a5c4c931e84bc98d0c62f96d04343d225323cf8f2f999283fca6bc5'


def replace(text, before, after):
    require(text.count(before)==1, 'Isolated media source drift: '+before[:65])
    return text.replace(before,after)


def seed_info(directory):
    require(revision(K80)==sources.K80,'K80 source changed')
    p=directory/PACKED
    r=json.loads((directory/'seed.json').read_text())
    meta,_=runpy.run_path(str(CODEC))['inspect'](p)
    require((r['build'],r['version'],r['volume_uuid'])==(BUILD,VERSION,VOLUME)
            and r['skip_setup'] is True and r['profiles']==official() and r['fsck']
            and r['data_mount_owner']==[0,0] and r['round_trip_verified']
            and meta==r['output'] and meta['bytes']==4<<30
            and meta['encoded_sha256']==r['data_ramdisk_sha256']==SEED_SHA,'Unqualified fresh Data')
    return meta


def driver_text(ram_trace=False):
    # Adapt the newer in-tree K80 driver to the interfaces used by the reference transform.
    text=DRIVER.read_text()
    text=replace(text, '  const unsigned storeMode = native_ufs_store_mode();\n  if (storeMode != 1 && storeMode != 2) return false;',
                 '  if (!&native_ufs_store_mode || native_ufs_store_mode() != 1) return false;')
    text=replace(text,'    *value = native_ufs_store_mode() != 2;',
                 '    *value = isBig && &native_ufs_store_mode && native_ufs_store_mode() == 1;')
    text=replace(text,'      if (native_ufs_store_mode() == 2 && (directFailed || !native_ufs_store_sync()))\n        status = kIOReturnIOError;', '')
    fn,=[n for n in ast.parse((PATCH/'build-writable.py').read_text()).body
         if isinstance(n,ast.FunctionDef) and n.name=='modify_isolated_ramblock']
    env=dict(HERE=PATCH,checked_replace=replace)
    exec(compile(ast.Module(body=[fn],type_ignores=[]),'<K80 isolated RamBlock>','exec'),env)
    text=env['modify_isolated_ramblock'](text)
    text=replace(text,'#include "ZornPersistentDataMedia26.inc"',
                 '#define ZORN_ISOLATED_MIGRATION_DATA 1\n#include "NX721JIsolatedMedia26.inc"')
    if ram_trace:
        import ram_trace26 as rt
        text=rt.media(text)
        text=replace(text,str(PATCH/'ZornIsolatedDataSelection26.inc'),'NX721JIsolatedSelection26.inc')
    return replace(text,'  registerService();',
                   '  IOLog("NX721J UNIXNU isolated 23G90 seed verified, volatile HFSX ready\\n");\n  registerService();')


def storage_args():
    api=runpy.run_path(str(K80/'scripts/build-zorn-ios26-kernel.py'))
    fn=api['stage_storage']
    nodes=ast.parse(inspect.getsource(fn)).body[0].body
    first=next(i for i,n in enumerate(nodes) if isinstance(n,ast.Assign) and ast.unparse(n.targets[0])=='xnu_src')
    last=next(i for i,n in enumerate(nodes) if isinstance(n,ast.AnnAssign) and ast.unparse(n.target)=='tasks')
    env=dict(fn.__globals__,up={'hakios':PREP/'hakios-arm64e-dada'},out_dir=KERNEL,
             st_src=PREP/'IOStorageFamily',st_out=KERNEL/'storage-objs',
             gen_dir=KERNEL/'storage-objs/generated',sdk=api['detect_sdk'](None),gen_dev_dir=None)
    exec(compile(ast.Module(body=nodes[first:last],type_ignores=[]),'<K80 storage flags>','exec'),env)
    return env['cxx_base']


def compile_media(dest,report,seed,*,ram_trace=False):
    meta=seed_info(seed)
    d=report/'isolated';d.mkdir()
    for name in (PACKED,'seed.json','fsck.log'):shutil.copyfile(seed/name,d/name)
    # PID 1 in the installed root accepts 0..2. Mode 2 is the existing HFSX mount ABI.
    # UFS store mode stays zero. The selector still requires the exclusive RAM argument.
    media=replace((PATCH/'ZornPersistentDataMedia26.inc').read_text(),
                  '    const int mode = 3;', '    const int mode = 2;')
    (d/'NX721JIsolatedMedia26.inc').write_text(media)
    if ram_trace:
        import ram_trace26 as rt
        (d/'NX721JIsolatedSelection26.inc').write_text(rt.selection((PATCH/'ZornIsolatedDataSelection26.inc').read_text()))
    src=d/'NX721JIsolated26.cpp';src.write_text(driver_text(ram_trace))
    owner=KERNEL/'NX721JUfsOwner26.cpp'
    osrc=d/owner.name
    owner_text=owner.read_text()
    if ram_trace:
        owner_text=replace(owner_text, 'extern "C" unsigned zorn26_install_retained_personalities();',
                           rt.DECL+'extern "C" unsigned zorn26_install_retained_personalities();')
        owner_text=replace(owner_text, '    const auto stage = zorn26_install_retained_personalities();\n    __atomic_store_n(&retainedCatalogueStage, stage, __ATOMIC_RELEASE);',
                           '    const auto stage = zorn26_install_retained_personalities();\n    nx6_emit(0x18a,0,stage,0);\n    __atomic_store_n(&retainedCatalogueStage, stage, __ATOMIC_RELEASE);')
    osrc.write_text(replace(replace(owner_text,'static unsigned retainedCatalogueStage;',
        'extern "C" bool zorn26_isolated_data_selected();\nstatic unsigned retainedCatalogueStage;'),
        '    if (native_ufs_store_mode() != 2)\n        return;',
        '    if (!zorn26_isolated_data_selected() || native_ufs_store_mode() != 0)\n        return;'))
    slot=Path('storage-objs/NativeRamBlock.cpo')
    args=storage_args()
    with tempfile.TemporaryDirectory(dir=report) as t:
        tmp=Path(t)
        def build(input_path,output):
            subprocess.run([*args,'-o',output,input_path],check=True)
        build(DRIVER,tmp/'ref.o')
        require(sha(tmp/'ref.o')==sha(KERNEL/slot),'Storage baseline mismatch')
        # Generate only in scratch. Keep the embedded seed in immutable __TEXT.
        header=tmp/'ZornRetainedPackedSeed26.inc'
        identity=bytes.fromhex(meta['sha256'])
        with header.open('w') as f:
            f.write('static constexpr unsigned char zornIsolatedSeedIdentity[32]={'+','.join(map(str,identity))+'};\n')
            f.write('static constexpr char zornRetainedPackedSeed[]=\n')
            blob=(d/PACKED).read_bytes()
            for i in range(0,len(blob),512):
                f.write('"\\x'+blob[i:i+512].hex(' ',1).replace(' ','\\x')+'"\n')
            f.write(';\n')
        args.extend(['-iquote',str(tmp)])
        build(src,dest/slot)
        symbols=subprocess.check_output(['xcrun','nm','-u',dest/slot],text=True)
        require('native_ufs_store_' not in symbols and 'admit_writable_ramblock' not in symbols,
                'Volatile RamBlock still references backing store')
        old=timeout26.OBJECT
        try:
            timeout26.OBJECT=OWNER
            build_owner=timeout26.compiler(K80,KERNEL)
            build_owner(owner,tmp/'baseline.cpo',tmp/'logs')
            require(sha(tmp/'baseline.cpo')==sha(KERNEL/'board-objs'/OWNER),'Owner baseline mismatch')
            build_owner(osrc,dest/'board-objs'/OWNER,tmp/'logs',extra_flags=('-iquote',str(KERNEL)))
        finally:timeout26.OBJECT=old
    proof=dict(builder=sha(Path(__file__)),selector=SELECTOR,ufs_store=False,ram_limit_mib=1280,
               data_seed=meta,driver=sha(dest/slot),owner=sha(dest/'board-objs'/OWNER),
               baseline_driver=sha(KERNEL/slot),baseline_owner=sha(KERNEL/'board-objs'/OWNER),
               sources={p.name:sha(p) for p in d.iterdir()},hardware_validated=False)
    (report/'isolated.json').write_text(json.dumps(proof,indent=2)+'\n')
    print('PASS exact original storage and owner objects, isolated RAM-only media',flush=True)


def isolate_launch(text, *, ram_trace=False):
    # K80's full stock app copy alone needs almost the entire 1280 MiB sparse budget.
    # Keep that installation path and old migration records out of the fresh RAM trial.
    text=replace(text,'#include "NX721JMigration26.inc"',
                 'extern bool zorn26_isolated_data_selected(void);\n#include "NX721JMigration26.inc"')
    text=replace(text,'\t\tzorn26_data_housekeeping(p);',
                 '''        if (zorn26_isolated_data_selected()) {
            if (native_ufs_store_mode() != 0) { error = EINVAL; goto bad_notrans; }
            printf("NX721J UNIXNU fresh Data before launchd, no persistent app staging\\n");
        } else {
        zorn26_data_housekeeping(p);''')
    if ram_trace:
        anchor='            printf("NX721J UNIXNU fresh Data'
        text=replace(text,anchor,'            nx6_emit(0x186,0,0,0);\n'+anchor)
    return replace(text,'\t\terror = zorn26_prepare_session_directories(p);',
                   '        }\n\t\terror = zorn26_prepare_session_directories(p);')


def isolate_session(text):
    return replace(replace(text, 'extern unsigned native_ufs_store_mode(void);',
        'extern unsigned native_ufs_store_mode(void);\nextern bool zorn26_isolated_data_selected(void);'),
        'native_ufs_store_mode() != 2 || !zorn26_platform_recovery_ready()',
        'native_ufs_store_mode() != 0 || !zorn26_isolated_data_selected() || !zorn26_platform_recovery_ready()')


def check(result,enabled,ram_trace=False):
    d=result/'isolated';f=result/'linked/kernel.macho'
    raw=f.read_bytes()
    if not enabled:
        require(MARKER not in raw and not d.exists() and not (result/'isolated.json').exists(),
                'RAM-only Data requires explicit selection')
        return None
    meta=seed_info(d)
    r=json.loads((result/'isolated.json').read_text())
    require(r['builder']==sha(Path(__file__)) and r['selector']==SELECTOR and r['ufs_store'] is False
            and r['data_seed']==meta and r['sources']=={p.name:sha(p) for p in d.iterdir()}
            and r['baseline_driver']==sha(KERNEL/'storage-objs/NativeRamBlock.cpo')
            and r['baseline_owner']==sha(KERNEL/'board-objs'/OWNER)
            and (d/'NX721JIsolated26.cpp').read_text()==driver_text(ram_trace),'Isolated source or seed drift')
    require(raw.count((d/PACKED).read_bytes())==1 and MARKER in raw and
            b'NX721J UNIXNU fresh Data before launchd' in raw and
            b'zorn26_migration_ram_data\0' in raw and b'NX721J BUDDY ' not in raw,
            'Missing or conflicting isolated Data in kernel')
    return dict(r,kernel_sha256=sha(f),skip_setup=True,physical_data_selected=False,
                migration_resume_active=False,stock_app_staging_active=False)
