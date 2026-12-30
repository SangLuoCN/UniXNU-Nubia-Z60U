"""Build the NX721J R6 trial. No direct device operations."""
import json
from pathlib import Path
import runpy
import secrets
import shutil
import subprocess
import tempfile

from firmware26 import require, sha
import progress26
from progress26 import insert

HERE = Path(__file__).resolve().parent
ZERO = '1441825162344efa185742a083da6953e8aad33d36b91ecf2fb38f849a856b97'
HEADERS = ['NX721JProgress26.inc','NX721JTrace26.h','NX721JTraceStore26.inc',
           'NX721JPidTrace26.inc','NX721JStageSource26.inc']
EMIT = 'extern void nx6_emit(unsigned,int,uint64_t,uint64_t);'


def gap_ok(base):
    path=base/'Z60U-output/NX721J-23G90-R6-readonly/gap.json'
    g=json.loads(path.read_bytes())
    require(g['checked'] and g['paired'] and g['gpt_pinned_both'] and g['no_write_or_discard']
            and g['device']=='sda13' and g['logical_block']==4096 and g['partition_first_lba']==107224832
            and (g['root_end_relative_block'],g['data_start_relative_block'])==(14680320,15466496)
            and g['gap_bytes']==3220176896 and g['expected_zero_sha256']==ZERO
            and [(v['view'],v['relative_to_view'],v['bytes'],v['sha256']) for v in g['views']]==[
                ('sda13',14680320,3220176896,ZERO),('sda',121905152,3220176896,ZERO)],'R6 requires the verified empty gap')
    return sha(path)


def swap(text, before, after):
    require(text.count(before)==1,'Unexpected source anchor: '+before[:100])
    return text.replace(before,after)


def ufs(text):
    text=insert(text,'#include "ZornUfsCore26.h"','''#include <kern/thread.h>
#include "ZornRootWindow26.h"
#include "NX721JTrace26.h"
#include "nx6_id.h"''')
    text=insert(text,'static IOReturn hostSubmit (uint32_t direction, uint32_t dataBytes, uint32_t timeoutUs, uint32_t *ocs)',
                'static bool nx6Issued;\nstatic uint32_t nx6Slot;')
    text=swap(text,'''  if (direction == 1 && !writableCommandAllowed(gHost.virt+kUcdOffset,direction,dataBytes))
    return kIOReturnNotPermitted;
  if (!houjiUfsReadCommandAllowed(''', '''  if (nx6Issued) {
    if (!NxTrace::allow(gHost.virt+kUcdOffset,direction,dataBytes,true,nx6Slot))
      return kIOReturnNotPermitted;
  } else {
    if (direction == 1 && !writableCommandAllowed(gHost.virt+kUcdOffset,direction,dataBytes))
      return kIOReturnNotPermitted;
    if (!houjiUfsReadCommandAllowed(''')
    text=insert(text,'  if (!timeoutUs || dataBytes > kDataMax || (dataBytes & 3) ||','  }')
    return insert(text,'#include "ZornModemRead26.inc"','#include "NX721JTraceStore26.inc"',after=True)


def change(name, text):
    if name=='bsd_init':
        text=insert(text,'extern void zorn_ufs_root_mount_record26(int actualMountedDevice);',
                    EMIT+'\nextern void nx6_start(void);')
        text=insert(text,'\tzorn26_start_persistent_data_media();','''    extern bool zorn26SignedNativeRootMatches(vnode_t, dev_t);
    if (zorn26SignedNativeRootMatches(rootvnode,rootdev)) nx6_start();
    nx6_emit(0x101,0,0,0);''')
        text=insert(text,'\tload_init_program(p);','    nx6_emit(0x102,0,0,0);')
        return insert(text,'\tload_init_program(p);','    nx6_emit(0x105,0,0,0);',after=True)
    text=progress26.edit(name,text)
    if name=='systemcalls':
        text=insert(text,'#include "ZornUserlandProgress26.h"','#include "NX721JPidTrace26.inc"',after=True)
        text=insert(text,'        nx5_pid1_enter(code);','        nx6_sys(code,0,0);')
        for pid in ('pid','proc_getpid(proc)'):
            key='    if('+pid+'==1)zorn26_userland_progress_return(code,error);'
            text=insert(text,key,'    if ('+pid+'==1) nx6_sys(code,error,1);',after=True)
        return text
    if name=='houji_recovery26':return text
    if name=='kern_exec':
        text=insert(text,'#include "ZornNativeStagedApps26.inc"',EMIT)
        text=insert(text,'\tbool zorn_launchd_exec = false;', '    unsigned nx6_service=0;')
        text=insert(text,'\t/* Use excpath, which contains the copyin-ed exec path */','''    if (!strcmp(excpath,"/usr/libexec/usermanagerd")) nx6_service=1;
    else if (!strcmp(excpath,"/System/Library/CoreServices/SpringBoard.app/SpringBoard")) nx6_service=2;
    else if (!strcmp(excpath,"/usr/libexec/backboardd")) nx6_service=3;
    else if (!strcmp(excpath,"/usr/libexec/launchd_cache_loader")) nx6_service=4;
    if (nx6_service) nx6_emit(0x120,0,nx6_service,0);''')
        text=insert(text,'\tif (zorn_launchd_exec) __atomic_store_n(&zorn26_launchd_activation_errno, error, __ATOMIC_RELEASE);',
                    '    if (nx6_service) nx6_emit(0x121,error,nx6_service,0);')
        text=insert(text,'\t\terror = zorn26_prepare_session_directories(p);',
                    '        nx6_emit(0x119,error,zorn26_session_dir_index,0);',after=True)
        text=insert(text,'\t\terror = zorn26_native_staged_prepare(p);',
                    '        nx6_emit(0x118,error,native_staged_apps_files,native_staged_apps_bytes);',after=True)
        return text
    require(name=='stage','unknown source')
    text=insert(text,'static int\nzorn26_native_staged_prepare(proc_t p)', '#include "NX721JStageSource26.inc"')
    text=swap(text,'    error = vnode_lookup("/Applications", VNODE_LOOKUP_NOFOLLOW, &source, ctx);',
              '''    error = vnode_lookup("/private/var", VNODE_LOOKUP_NOFOLLOW, &data, ctx);
    if (!error) {
        error = nx6_stage_source(data,&source,ctx);
        vnode_put(data);
    }''')
    text=insert(text,'static uint64_t native_staged_apps_bytes;', 'static uint64_t nx6Bundle;')
    text=insert(text,'\t\t\tconst uint64_t bit = root ? zorn26_staging_bundle_bit(name) : 0;',
                '            if (root) nx6Bundle=bit;',after=True)
    text=insert(text,'\t\t\tconst char *rel = pending.pool + pending.at[--pending.count];',
                '''            for (unsigned i=0; i<ZORN_STAGING_BUNDLE_COUNT; i++) {
                const size_t n=strlen(zorn26StagedBundles[i]);
                if (!strncmp(rel,zorn26StagedBundles[i],n) && (rel[n]==0 || rel[n]=='/')) {
                    nx6Bundle=UINT64_C(1)<<i;
                    break;
                }
            }''',after=True)
    text=insert(text,'\t\t\t\t\t\tnative_staged_apps_files++;',
                '                        nx6_emit(0x124,0,nx6Bundle,native_staged_apps_bytes);',after=True)
    text=insert(text,'        const bool complete = vnode_vtype(marker) == VREG;',
                '        nx6_emit(0x112,complete ? 0 : EINVAL,0,0);',after=True)
    text=insert(text,'\t\t\tif (root && !bit) continue;',
                '            if (root) nx6_emit(0x113,0,bit,zorn26_installed_apps_mask & bit);',after=True)
    text=insert(text,'\t\t\t\tnative_staged_apps_fail(child_error);',
                '                nx6_emit(0x114,child_error,nx6Bundle,native_staged_apps_files);')
    text=insert(text,'\tif (!error && root && !native_staged_apps_failed &&',
                '    if (root) nx6_emit(0x115,error,directories,zorn26_installed_apps_mask);')
    text=insert(text,'\tnative_staged_apps_failed++;',
                '    if (native_staged_apps_failed < 64) nx6_emit(0x116,error,nx6Bundle,native_staged_apps_files);')
    text=insert(text,'            error = zorn26_commit_staged_apps(ctx);',
                '        nx6_emit(0x117,error,native_staged_apps_files,native_staged_apps_bytes);',after=True)
    # Record file offsets and operation IDs on failure. Never export path strings.
    text=insert(text,'\terror = vnode_open(path, O_CREAT | O_TRUNC | FWRITE | O_NOFOLLOW, mode, 0, &vp, ctx);',
                '    if (error) nx6_emit(0x122,error,1,native_staged_apps_files);',after=True)
    text=insert(text,'\t\tint length = (int)chunk - resid;', '        if (error) nx6_emit(0x122,error,2,at);')
    text=insert(text,'\t\tat += length;', '        if (error) nx6_emit(0x122,error,3,at);')
    text=insert(text,'\t\t\terror = VNOP_FSYNC(vp, MNT_WAIT, ctx);',
                '            if (error) nx6_emit(0x122,error,4,native_staged_apps_files);',after=True)
    return text


def compile_storage(kernel,d,base,receipt,target,*,cow=False):
    """Use original K80 compiler command on a private manifest of one board object."""
    ref=base/'references/UniXNU-zorn'
    script=runpy.run_path(str(ref/'scripts/build-zorn-ios26-kernel.py'))
    unit,=[u for u in json.loads((kernel/'nx-board-compile.json').read_text())['units']
           if u['source']==str(kernel/'NX721JUfsCore26.cpp')]
    require(unit['output']=='1233-ZornUfsCore26.cpo','unexpected UFS unit')
    build=d/'board'
    build.mkdir()
    for sub in ('obj26','xnu-src','kernel-support'):
        (build/sub).symlink_to(kernel/sub,target_is_directory=True)
    manifest=d/'board.json'
    stage=script['stage_board']
    stage.__globals__['BOARD_MANIFEST']=manifest
    cache=base/'references/UniXNU-Nubia-Z60U/out/nx721j-23g90/sources/hakios-arm64e-dada'
    import target_assets26
    gpu=target_assets26.select(ref,kernel.parent)/'gpu'
    original=kernel/'board-objs'/unit['output']
    require(sha(original)==sha(target) and not original.samefile(target),'UFS destination is not isolated')
    def run(path):
        manifest.write_text(json.dumps({'units':[dict(unit,source=str(path))]}))
        compiled=build/'board-objs'/unit['output']
        compiled.unlink(missing_ok=True)
        stage({'hakios':cache},build,kernel.parent/'UniXNU',script['detect_sdk'](None),1,gpu,
              gen_dev_dir=kernel/'nx-headers')
        return compiled
    path=Path(unit['source'])
    require(sha(run(path))==sha(original),'recompiled UFS baseline mismatch')
    modified=d/path.name
    text=ufs(path.read_text())
    if cow:
        require((d/'ZornPersistentRamBlockStore26.inc').is_file(),'No read-only Data backend')
        text=swap(text,'#include "ZornPersistentRamBlockStore26.inc"','#include "ZornPersistentRamBlockStore26.inc"')
        text=swap(text,'namespace ZornUfsCore26 {\n#include "RootTransportLayout.h"',
                  'extern "C" void nx6_emit(unsigned,int,uint64_t,uint64_t);\n#include "NX721JCowSamples26.inc"\nnamespace ZornUfsCore26 {\n#include "RootTransportLayout.h"')
    modified.write_text(text)
    shutil.copyfile(run(modified),target)
    require(sha(target)!=sha(original),'UFS trace missing')
    receipt['ufs']=dict(source=sha(path),baseline=sha(original),diagnostic=sha(target),edited_source=sha(modified))


def compile_trace(kernel,dest,report):
    base=kernel.parents[2]
    receipt={'builder':sha(Path(__file__)),'previous_instrumentation':sha(HERE/'progress26.py'),
             'preflight':gap_ok(base),'headers':{n:sha(HERE/n) for n in HEADERS}}
    tree=kernel/'xnu-src'
    with tempfile.TemporaryDirectory(dir=report) as tmp:
        d=Path(tmp)
        for n in HEADERS:shutil.copyfile(HERE/n,d/n)
        display=d/'NX721JProgress26.inc'
        text=insert(display.read_text(),'static unsigned nx5_last;',EMIT)
        text=insert(text,'    Hjt26Surface s;', '    nx6_emit(phase,result,detail,0);')
        display.write_text(text)
        stage=tree/'EXTERNAL_HEADERS/zorn26/ZornNativeStagedApps26.inc'
        (d/stage.name).write_text(change('stage',stage.read_text()))
        sessions=stage.with_name('ZornSessionDirectories26.inc')
        session_log=insert(sessions.read_text(),'        (va.va_mode & 0022))) error = EINVAL;',
                           '''    if (VATTR_IS_SUPPORTED(&va,va_uid) && VATTR_IS_SUPPORTED(&va,va_gid) &&
        VATTR_IS_SUPPORTED(&va,va_mode))
        nx6_emit(0x11a,error,((uint64_t)va.va_uid<<32)|(uint32_t)va.va_gid,
            ((uint64_t)(uint32_t)zorn26_session_dir_index<<32)|(uint32_t)va.va_mode);''',after=True)
        (d/sessions.name).write_text(session_log)
        receipt['session']=sha(d/sessions.name)
        tag=secrets.token_bytes(16)
        (d/'nx6_id.h').write_text('static const uint8_t nx6Id[16] __attribute__((used,aligned(16)))={'+','.join(map(str,tag))+'};\n')
        receipt.update(trial_id=tag.hex(),relative_lba=14942208,absolute_lba=122167040,
                       block_count=512,block_size=4096,stage_base=sha(stage),stage=sha(d/stage.name))
        for name in ['kern_exec','systemcalls','houji_recovery26','bsd_init']:
            recipe,=(kernel/'obj26').rglob(name+'.o.json')
            conf=json.loads(recipe.read_text().strip().rstrip(','))
            args=conf['arguments']
            source=Path(conf['file'])
            before=recipe.with_suffix('')
            target=dest/'obj26'/before.relative_to(kernel/'obj26')
            require(source.is_relative_to(tree) and source.stem==name and
                    args[2:6]==[str(source),'-o',name+'.o','-c'] and not before.samefile(target)
                    and sha(before)==sha(target),'original XNU object')
            args[4]=str(d/'baseline.o')
            subprocess.run(args,check=True,cwd=conf['directory'])
            require(sha(d/'baseline.o')==sha(before),'recompiled XNU baseline mismatch '+name)
            modified=d/source.name
            modified.write_text(change(name,source.read_text()))
            args[2]=str(modified)
            args[4]=str(target)
            args.extend(['-iquote',str(source.parent)])
            subprocess.run(args,check=True,cwd=conf['directory'])
            require(sha(target)!=sha(before),'unchanged '+name)
            receipt[name]=dict(source=sha(source),baseline=sha(before),diagnostic=sha(target),
                               edited_source=sha(modified),recipe=sha(recipe))
        compile_storage(kernel,d,base,receipt,dest/'board-objs/1233-ZornUfsCore26.cpo')
    (report/'objects.json').write_text(json.dumps(receipt,indent=2)+'\n')
    print('PASS byte-exact 4 XNU objects and K80 UFS baseline, rebuilt for R6 trace',tag.hex())


def recompile(base, ws, reference):
    import common26
    lab=base/'.local-build/nx26'
    original=base/'Z60U-output/NX721J-iOS26.6.2'
    gap_ok(base)
    require(sha(original/'linked/kernel.macho')==progress26.R4_KERNEL,'original changed')
    result=ws/'progress'
    result.mkdir(parents=True,exist_ok=False)
    for path in ['tc','pid1']:shutil.copytree(original/path,result/path)
    common26.link_audit(reference,lab,output=original,snapshots=base/'inputs/NX721J-R28-install',
                        trace=result,capture=True)
    return check_kernel(result,original,lab)


def check_kernel(result,original,lab):
    read=lambda path:json.loads(path.read_bytes())
    base=lab.parents[1]
    obj=read(result/'objects.json')
    require(sha(HERE/'progress26.py')==obj['previous_instrumentation'] and
            obj['builder']==sha(Path(__file__)) and obj['preflight']==gap_ok(base) and
            obj['headers']=={n:sha(HERE/n) for n in HEADERS},'R6 source or gap drift')
    require((obj['relative_lba'],obj['absolute_lba'],obj['block_count'],obj['block_size'])==
            (14942208,122167040,512,4096),'wrong R6 range')
    build=read(result/'linked/build-manifest.json')
    prior=read(original/'linked/build-manifest.json')
    for name in ['profile','target','group_counts','total_objects','undefined_symbols',
                 'root_sha256','root_uuid','trust_cdhashes']:
        require(build[name]==prior[name], 'Link contract '+name)
    require(sha(original/'linked/kernel.macho')==prior['kernel_sha256']==progress26.R4_KERNEL,'base')
    for path in ['pid1/init','pid1/pid1-receipt.json','tc/original-static-23g90.bundle']:
        require(sha(result/path)==sha(original/path), 'Changed userland or cache')
    kernel=lab/'kernel'
    for name in ['kern_exec','systemcalls','houji_recovery26','bsd_init']:
        recipe,=(kernel/'obj26').rglob(name+'.o.json')
        require(sha(recipe)==obj[name]['recipe'] and sha(recipe.with_suffix(''))==obj[name]['baseline']
                and obj[name]['baseline']!=obj[name]['diagnostic'],'baseline object '+name)
    require(sha(kernel/'board-objs/1233-ZornUfsCore26.cpo')==obj['ufs']['baseline']!=obj['ufs']['diagnostic'],
            'UFS baseline')
    f=result/'linked/kernel.macho'
    require(sha(f)==build['kernel_sha256']!=prior['kernel_sha256'],'R6 image')
    symbols=subprocess.check_output(['xcrun','nm','-n',f],text=True)
    for label in ['_nx5_progress','_nx5_pid1_enter','_nx6_emit','_nx6_start',
                  '_zorn26_platform_trial_start','_zorn26_boot_stage328','_zornVerifyRootReadPolicy26',
                  '_zorn26SignedNativeRootMatches','_zorn26_admit_writable_ramblock']:
        require(any(line.endswith(' '+label) for line in symbols.splitlines()),'Missing '+label)
    data=f.read_bytes()
    require(bytes.fromhex(obj['trial_id']) in data and b'staged_system_apps\x00' in data,
            'R6 identity/source missing')
    return build['kernel_sha256']
