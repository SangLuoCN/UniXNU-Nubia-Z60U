"""R7: keep R6 media selection, activate HFSX readers and isolate the next trace."""
from pathlib import Path
import json
import secrets
import shutil
import subprocess
import tempfile

import capture26 as parent
import progress26
from capture26 import insert, swap, compile_storage, EMIT
from firmware26 import require,sha

HERE=Path(__file__).resolve().parent
HEADERS=parent.HEADERS+['NX721JDecmpfs26.inc','NX721JDecmpfsRegister26.inc']
UNITS=('kern_exec','systemcalls','houji_recovery26','bsd_init','decmpfs')
REL,ABS=14942720,122167552


def gap_ok(base):
    previous=parent.gap_ok(base)
    proof=base/'Z60U-output/NX721J-23G90-R7-readonly/preflight.json'
    m=json.loads(proof.read_bytes())
    require(m['previous_gap_sha256']==previous and m['paired_recovery'] and m['no_writes']
            and m['blank_both_views'] and m['gpt_matches'] and m['blocks']==512
            and m['r7_absolute']==ABS and m['r7_relative']==REL
            and m['r6_preserved']=='1d174052a988df0ab3414c0b0d3875de60616a637c2986778c8d8ff27545fbb4'
            and m['zero_sha256']=='5647f05ec18958947d32874eeb788fa396a05d0bab7c1b71f112ceb7e9b31eee',
            'Expected empty window directly after intact R6 log')
    return sha(proof)


def headers(d):
    for n in HEADERS:shutil.copyfile(HERE/n,d/n)
    p=d/'NX721JTrace26.h'
    p.write_text(swap(p.read_text(),'Base = 122167040;  // LUN 0, aligned 57 GiB into unixnu',
                      'Base = 122167552;  // R7 starts after all 512 R6 pages'))
    p=d/'NX721JTraceStore26.inc'
    st=swap(p.read_text(),'kZornUnixnuFirst + 57ULL * 262144);',
            'kZornUnixnuFirst + 57ULL * 262144 + 512);')
    # Preserve first failures and powers of two for repeated per-file errors.
    st=insert(st,'    static unsigned files, other;', '''    static unsigned repeat[5];
    unsigned classId=code==0x114 ? 1 : code==0x116 ? 2 : code==0x122 ? 3 : code==0x123 ? 4 : 0;
    if (error && classId) {
        unsigned n=__atomic_add_fetch(&repeat[classId],1u,__ATOMIC_RELAXED);
        if (n>8 && (n & (n-1))) return;
    }''')
    p.write_text(st)
    p=d/'NX721JProgress26.inc'
    st=insert(p.read_text(),'static unsigned nx5_last;',EMIT)
    p.write_text(insert(st,'    Hjt26Surface s;', '    nx6_emit(phase,result,detail,0);'))


def change(name,text):
    if name=='decmpfs':
        text=insert(text,'#pragma mark --- decmpfs initialization ---',
                    '#include "NX721JDecmpfsRegister26.inc"')
        return insert(text,'\tregister_decmpfs_decompressor(CMP_Type1, &Type1Reg);',
                      '\tnx7_register();',after=True)
    text=parent.change(name,text)
    if name=='bsd_init':
        text=swap(text,'if (zorn26SignedNativeRootMatches(rootvnode,rootdev)) nx6_start();',
                  '''if (zorn26SignedNativeRootMatches(rootvnode,rootdev)) {
        extern void nx7_report_registration(void);
        nx6_start();
        nx7_report_registration();
    }''')
    if name=='stage':
        text=insert(text,'\tint error = VNOP_OPEN(source, FREAD, ctx);',
                    '\tif (error) nx6_emit(0x123,error,nx6Bundle,native_staged_apps_files);',after=True)
        text=insert(text,'    zorn26_finish_native_staging(error, 2);',
                    '    nx6_emit(0x125,native_staged_apps_error,native_staged_apps_failed,native_staged_apps_files);')
    return text


def compile_trace(kernel,dest,report):
    base=kernel.parents[2]
    receipt={'builder':sha(Path(__file__)),'parent':sha(HERE/'capture26.py'),'previous_instrumentation':sha(HERE/'progress26.py'),
             'preflight':gap_ok(base),'headers':{n:sha(HERE/n) for n in HEADERS}}
    tree=kernel/'xnu-src'
    with tempfile.TemporaryDirectory(dir=report) as tmp:
        d=Path(tmp)
        headers(d)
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
        receipt.update(trial_id=tag.hex(),relative_lba=REL,absolute_lba=ABS,
                       block_count=512,block_size=4096,stage_base=sha(stage),stage=sha(d/stage.name))
        for name in UNITS:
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
            args.extend(['-iquote',str(source.parent),'-iquote',str(tree/'bsd')])
            subprocess.run(args,check=True,cwd=conf['directory'])
            require(sha(target)!=sha(before),'unchanged '+name)
            receipt[name]=dict(source=sha(source),baseline=sha(before),diagnostic=sha(target),
                               edited_source=sha(modified),recipe=sha(recipe))
        compile_storage(kernel,d,base,receipt,dest/'board-objs/1233-ZornUfsCore26.cpo')
    (report/'objects.json').write_text(json.dumps(receipt,indent=2)+'\n')
    print('PASS byte-exact 5 XNU objects and K80 UFS baseline, rebuilt for R7 trace',tag.hex())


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
                        trace=result,capture="R7")
    return check_kernel(result,original,lab)


def check_kernel(result,original,lab):
    read=lambda path:json.loads(path.read_bytes())
    base=lab.parents[1]
    obj=read(result/'objects.json')
    require(sha(HERE/'capture26.py')==obj['parent'],'R6 source drift')
    require(sha(HERE/'progress26.py')==obj['previous_instrumentation'] and
            obj['builder']==sha(Path(__file__)) and obj['preflight']==gap_ok(base) and
            obj['headers']=={n:sha(HERE/n) for n in HEADERS},'R7 source or gap drift')
    require((obj['relative_lba'],obj['absolute_lba'],obj['block_count'],obj['block_size'])==
            (REL,ABS,512,4096),'wrong R7 range')
    build=read(result/'linked/build-manifest.json')
    prior=read(original/'linked/build-manifest.json')
    for name in ['profile','target','group_counts','total_objects','undefined_symbols',
                 'root_sha256','root_uuid','trust_cdhashes']:
        require(build[name]==prior[name], 'Link contract '+name)
    require(sha(original/'linked/kernel.macho')==prior['kernel_sha256']==progress26.R4_KERNEL,'base')
    for path in ['pid1/init','pid1/pid1-receipt.json','tc/original-static-23g90.bundle']:
        require(sha(result/path)==sha(original/path), 'Changed userland or cache')
    kernel=lab/'kernel'
    for name in UNITS:
        recipe,=(kernel/'obj26').rglob(name+'.o.json')
        require(sha(recipe)==obj[name]['recipe'] and sha(recipe.with_suffix(''))==obj[name]['baseline']
                and obj[name]['baseline']!=obj[name]['diagnostic'],'baseline object '+name)
    require(sha(kernel/'board-objs/1233-ZornUfsCore26.cpo')==obj['ufs']['baseline']!=obj['ufs']['diagnostic'],
            'UFS baseline')
    f=result/'linked/kernel.macho'
    require(sha(f)==build['kernel_sha256']!=prior['kernel_sha256'],'R7 image')
    symbols=subprocess.check_output(['xcrun','nm','-n',f],text=True)
    for label in ['_nx7_validate','_nx7_get','_nx7_report_registration','_zbm_decompress','_libdeflate_zlib_decompress_ex','_nx5_progress','_nx5_pid1_enter','_nx6_emit','_nx6_start',
                  '_zorn26_platform_trial_start','_zorn26_boot_stage328','_zornVerifyRootReadPolicy26',
                  '_zorn26SignedNativeRootMatches','_zorn26_admit_writable_ramblock']:
        require(any(line.endswith(' '+label) for line in symbols.splitlines()),'Missing '+label)
    data=f.read_bytes()
    require(bytes.fromhex(obj['trial_id']) in data and b'staged_system_apps\x00' in data,
            'R7 identity/source missing')
    return build['kernel_sha256']
