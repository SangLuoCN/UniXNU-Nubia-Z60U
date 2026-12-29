"""R9: bound the panic hold and record passive service observations before reset."""
from pathlib import Path
import json
import secrets
import shutil
import subprocess
import tempfile

import capture7 as previous
from capture26 import insert, swap, compile_storage, EMIT
from firmware26 import require, sha
import progress26

HERE = Path(__file__).resolve().parent
HEADERS = previous.HEADERS + ['NX721JTerminal26.h','NX721JServiceTrace26.inc']
UNITS = previous.UNITS + ('IOUserClient','IOService')
REL, ABS = 14943744, 122168576


def gap_ok(base):
    proof=base/'Z60U-output/NX721J-23G90-R9-readonly/preflight.json'
    m=json.loads(proof.read_bytes())
    require(m['paired'] and m['both_gpt'] and m['no_writes'] and m['double_read']
            and (m['relative_lba'],m['absolute_lba'],m['blocks'])==(REL,ABS,512)
            and m['zero_sha256']=='5647f05ec18958947d32874eeb788fa396a05d0bab7c1b71f112ceb7e9b31eee'
            and m['previous']==['1d174052a988df0ab3414c0b0d3875de60616a637c2986778c8d8ff27545fbb4',
                                '48103f536e4a90fa3e6a02f32d61d13e3c6c73e3e804ac54d80278d04ffcca20',
                                '214760fb8f658e4991eeca8b9c8a39b0bf7e065511c8ab08caed1d139f843432']
            and m['metadata_sha256']=='146a8f9d70ed04dd297fbd10a284fafec1d4f2a1174b9842746fa32e99f7357e',
            'R9 requires an empty log area, known R8 Data and preserved old logs')
    return sha(proof)


def headers(d):
    previous.headers(d)
    for n in HEADERS[len(previous.HEADERS):]:
        shutil.copyfile(HERE/n,d/n)
    p=d/'NX721JTrace26.h'
    p.write_text(swap(p.read_text(),'Base = 122167552;  // R7 starts after all 512 R6 pages',
                      'Base = 122168576;  // R9 follows R6 through R8'))
    p=d/'NX721JTraceStore26.inc'
    p.write_text(swap(p.read_text(),'kZornUnixnuFirst + 57ULL * 262144 + 512);',
                      'kZornUnixnuFirst + 57ULL * 262144 + 1536);'))


def change(name, text):
    if name=='IOUserClient':
        text=insert(text,'kern_return_t\ninternal_io_service_get_matching_services(',
                    '#include "NX721JServiceTrace26.inc"')
        text=insert(text,'\t\tOSIterator *found = IOService::getMatchingServices( dict );',
                    '        if (nx9_exact_provider(dict)) nx9_observe(2u);')
        text=insert(text,'\t\t*service = IOService::copyMatchingService( dict );',
                    '        const bool nx9_provider = nx9_exact_provider(dict);')
        return insert(text,'\t\tkr = *service ? kIOReturnSuccess : kIOReturnNotFound;',
                      '        if (nx9_provider) nx9_observe(*service ? 4u : 8u);',after=True)
    if name=='IOService':
        text=insert(text,'void\nIOService::registerService( IOOptionBits options )',
                    'extern "C" void nx9_observe(unsigned);')
        return insert(text,'\tstartMatching( options );\n}\n\nvoid\nIOService::startMatching(',
                      '''    const OSMetaClass *nx9_class = getMetaClass();
    if (nx9_class) {
        const char *name = nx9_class->getClassName();
        if (name && !strcmp(name,"AppleMobileFileIntegrity")) nx9_observe(1u);
    }''')
    text=previous.change(name,text)
    if name=='kern_exec':
        text=insert(text,'    if (nx6_service) nx6_emit(0x120,0,nx6_service,0);',
                    '''    extern void nx9_loader_point(unsigned);
    if (nx6_service==4) nx9_loader_point(1u);''')
        text=insert(text,'    if (nx6_service) nx6_emit(0x121,error,nx6_service,0);',
                    '    if (nx6_service==4) nx9_loader_point(2u);')
    if name=='houji_recovery26':
        text=insert(text,'void houji26_finish_trial(unsigned reason) {',
                    '#include "NX721JTerminal26.h"\nextern unsigned nx9_match_bits(void);')
        text=insert(text,'    if (__atomic_exchange_n(&terminal_entered, 1U, __ATOMIC_ACQ_REL))',
                    '    const uint64_t nx9_entry=__builtin_arm_rsr64("CNTPCT_EL0");')
        a=text.index('    const char *title = reason == 1 ?')
        b=text.index('    if (__atomic_load_n(&first_panic.state',a)
        text=text[:a]+'    const char *title = nx9_title(reason,nx9_match_bits());\n'+text[b:]
        a=text.index('    const unsigned pause_seconds = reason == 1')
        b=text.index('    size_t detail_length',a)
        text=text[:a]+'    const char *detail = "Requesting a system reset.";\n'+text[b:]
        a=text.index('        uint64_t duration = frequency * pause_seconds;')
        b=text.index('        while (__builtin_arm_rsr64',a)
        text=text[:a]+'''        uint64_t deadline = __atomic_load_n(&trial_deadline, __ATOMIC_ACQUIRE);
        uint64_t duration = nx9_hold_ticks(reason,frequency,nx9_entry,started,deadline);
'''+text[b:]
    return text


def obj_path(kernel,name):
    suffix='.cpo' if name.startswith('IO') else '.o'
    p,=(kernel/'obj26').rglob(name+suffix+'.json')
    return p


def compile_trace(kernel,dest,report):
    base=kernel.parents[2]
    receipt={'builder':sha(Path(__file__)),'r7_builder':sha(HERE/'capture7.py'),'parent':sha(HERE/'capture26.py'),'previous_instrumentation':sha(HERE/'progress26.py'),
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
            recipe=obj_path(kernel,name)
            conf=json.loads(recipe.read_text().strip().rstrip(','))
            args=conf['arguments']
            source=Path(conf['file'])
            before=recipe.with_suffix('')
            target=dest/'obj26'/before.relative_to(kernel/'obj26')
            require(source.is_relative_to(tree) and source.stem==name and
                    args[2:5]==[str(source),'-o',before.name] and '-c' in args and not before.samefile(target)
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
    print('PASS byte-exact 7 XNU objects and K80 UFS baseline, rebuilt for R9 trace',tag.hex())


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
                        trace=result,capture="R9")
    return check_kernel(result,original,lab)


def check_kernel(result,original,lab):
    read=lambda path:json.loads(path.read_bytes())
    base=lab.parents[1]
    obj=read(result/'objects.json')
    require(sha(HERE/'capture7.py')==obj['r7_builder'],'R7 builder drift')
    require(sha(HERE/'capture26.py')==obj['parent'],'R6 source drift')
    require(sha(HERE/'progress26.py')==obj['previous_instrumentation'] and
            obj['builder']==sha(Path(__file__)) and obj['preflight']==gap_ok(base) and
            obj['headers']=={n:sha(HERE/n) for n in HEADERS},'R9 source or gap drift')
    require((obj['relative_lba'],obj['absolute_lba'],obj['block_count'],obj['block_size'])==
            (REL,ABS,512,4096),'wrong R9 range')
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
        recipe=obj_path(kernel,name)
        require(sha(recipe)==obj[name]['recipe'] and sha(recipe.with_suffix(''))==obj[name]['baseline']
                and obj[name]['baseline']!=obj[name]['diagnostic'],'baseline object '+name)
    require(sha(kernel/'board-objs/1233-ZornUfsCore26.cpo')==obj['ufs']['baseline']!=obj['ufs']['diagnostic'],
            'UFS baseline')
    f=result/'linked/kernel.macho'
    require(sha(f)==build['kernel_sha256']!=prior['kernel_sha256'],'R9 image')
    symbols=subprocess.check_output(['xcrun','nm','-n',f],text=True)
    for label in ['_nx9_match_bits','_nx9_observe','_nx9_loader_point','_zorn26_prepare_session_directories','_nx7_validate','_nx7_get','_nx7_report_registration','_zbm_decompress','_libdeflate_zlib_decompress_ex','_nx5_progress','_nx5_pid1_enter','_nx6_emit','_nx6_start',
                  '_zorn26_platform_trial_start','_zorn26_boot_stage328','_zornVerifyRootReadPolicy26',
                  '_zorn26SignedNativeRootMatches','_zorn26_admit_writable_ramblock']:
        require(any(line.endswith(' '+label) for line in symbols.splitlines()),'Missing '+label)
    require('_nx8_prepare_var_owner' not in symbols, 'do not repeat R8 repair')
    data=f.read_bytes()
    require(b'RECOVERY IN 90S' not in data and b'NX R9: PANIC' in data, 'terminal policy')
    require(bytes.fromhex(obj['trial_id']) in data and b'staged_system_apps\x00' in data,
            'R9 identity/source missing')
    return build['kernel_sha256']
