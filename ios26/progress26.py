"""R5 host-only source instrumentation. Rebuild only three cloned objects."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

from firmware26 import require, sha

HERE = Path(__file__).resolve().parent
R4_KERNEL = '02f109fb2f08d36578ec2652f93a81b0bc900257367fd34b1073fa58e38e13e6'
EVENTS = 'extern void nx5_progress(unsigned, unsigned, int);\n'


def insert(text, at, extra, *, after=False):
    require(text.count(at) == 1, 'Unrecognized source position: ' + at)
    return text.replace(at, at + '\n' + extra if after else extra + '\n' + at)


def edit(name, text):
    if name == 'houji_recovery26':
        return insert(text, '// The panic formatter already owns the first message. Use its published',
                      '#include "NX721JProgress26.inc"')
    if name == 'systemcalls':
        text = insert(text, '#include "ZornUserlandProgress26.h"',
                      EVENTS + 'extern void nx5_pid1_enter(unsigned);')
        text = insert(text, '        zorn26_userland_progress_enter(code);', '''        nx5_pid1_enter(code);
        if (code == SYS_mount) nx5_progress(0xc1,0,0);
        if (code == SYS_fork) nx5_progress(0xc3,0,0);
        if (code == SYS_wait4) nx5_progress(0xc5,0,0);
        if (code == SYS_execve) nx5_progress(0xc6,0,0);''')
        return insert(text, '    if(pid==1)zorn26_userland_progress_return(code,error);',
                      '''    if (pid == 1) {
        if (code == SYS_mount) nx5_progress(0xc2,0,error);
        if (code == SYS_fork) nx5_progress(0xc4,0,error);
    }''', after=True)
    if name == 'kern_exec':
        text = insert(text, '#include "ZornNativeStagedApps26.inc"', EVENTS)
        for anchor, event in [
            ('zorn26_data_housekeeping(p);', 'nx5_progress(0xd0,0,0);'),
            ('error = zorn26_native_staged_prepare(p);', 'nx5_progress(0xd1,0,0);'),
            ('error = zorn26_prepare_session_directories(p);','nx5_progress(0xd6,0,0);'),
            ('zorn26_audio_hal_prepare(p);','nx5_progress(0xd7,0,0);'),
            ('zorn26_wpa_supplicant_prepare(p);','nx5_progress(0xd8,0,0);'),
            ('zorn26_metal_overlay_prepare(p);','nx5_progress(0xd9,0,0);'),
            ('zorn26_baseband_prepare(p);','nx5_progress(0xda,0,0);'),
        ]:
            text = insert(text, '\t\t'+anchor, '\t\t'+event)
        text = insert(text, '\t\tzorn26_baseband_prepare(p);', '\t\tnx5_progress(0xdb,0,0);',after=True)
        text = insert(text, '\t\terror = zorn26_native_staged_prepare(p);',
                      '\t\tif (error) nx5_progress(0xe1, (unsigned)native_staged_apps_files, error);',after=True)
        text = insert(text, '\t\terror = zorn26_prepare_session_directories(p);',
                      '\t\tif (error) nx5_progress(0xe2,(unsigned)zorn26_session_dir_index,error);',after=True)
        return insert(text, '\tif (zorn_launchd_exec) __atomic_store_n(&zorn26_launchd_activation_errno, error, __ATOMIC_RELEASE);',
                      '\tif (zorn_launchd_exec) nx5_progress(error ? 0xe3 : 0xdc,0,error);',after=True)
    require(name=='stage', 'Invalid R5 input')
    text = insert(text, '        strlcpy(path, "/private/var/staged_system_apps", MAXPATHLEN);',
                  '        nx5_progress(0xd2,0,0);')
    text = insert(text, '            zorn26_clean_dir_contents(p, scratch, path, 0, ctx);',
                  '            nx5_progress(0xd3,0,0);')
    text = insert(text, '            native_staged_apps_walk(p, scratch, source, path, MAXPATHLEN, buffer, chunk, ctx);',
                  '            nx5_progress(0xd4,0,0);')
    text = insert(text, '\t\t\t\t\t\tnative_staged_apps_files++;',
                  '\t\t\t\t\t\tif (native_staged_apps_files == 1 || !(native_staged_apps_files % 256)) nx5_progress(0xd4,1u+(unsigned)native_staged_apps_files/256,0);',after=True)
    return insert(text,'        if (!error && native_staged_apps_failed)',
                  '        nx5_progress(0xd5,(unsigned)native_staged_apps_files,0);')


def compile_trace(kernel, dest, report):
    tree = kernel / 'xnu-src'
    report.mkdir(parents=True, exist_ok=True)
    receipt = {}
    with tempfile.TemporaryDirectory(dir=report) as tmp:
        d = Path(tmp)
        display = HERE/'NX721JProgress26.inc'
        shutil.copyfile(display,d/display.name)
        stage=tree/'EXTERNAL_HEADERS/zorn26/ZornNativeStagedApps26.inc'
        (d/stage.name).write_text(edit('stage',stage.read_text()))
        for name in ['kern_exec','systemcalls','houji_recovery26']:
            recipe, = (kernel/'obj26').rglob(name+'.o.json')
            conf=json.loads(recipe.read_text().strip().rstrip(','))
            source = Path(conf['file'])
            args = conf['arguments']
            before = recipe.with_suffix('')
            target = dest/'obj26'/before.relative_to(kernel/'obj26')
            require(source.is_relative_to(tree) and source.stem==name and
                    args[2:6]==[str(source),'-o',name+'.o','-c'] and target.is_file()
                    and not before.samefile(target) and sha(before)==sha(target), 'object identity')
            # Verify the recovered command against the actual previous machine code.
            args[4]=str(d/'baseline.o')
            subprocess.run(args,check=True,cwd=conf['directory'])
            require(sha(d/'baseline.o')==sha(before), 'Baseline compile differed: '+name)
            modified=d/source.name
            modified.write_text(edit(name,source.read_text()))
            args[2]=str(modified)
            args[4]=str(target)
            args.extend(['-iquote',str(source.parent)])
            subprocess.run(args,check=True,cwd=conf['directory'])
            require(sha(before)!=sha(target),'Missing progress change')
            receipt[name]=dict(source=sha(source),baseline=sha(before),diagnostic=sha(target),
                               edited_source=sha(modified),recipe=sha(recipe))
        receipt['display']=sha(display)
        receipt['staging_original']=sha(stage)
        receipt['staging_instrumented']=sha(d/stage.name)
        receipt['builder']=sha(Path(__file__))
    (report/'objects.json').write_text(json.dumps(receipt,indent=2)+'\n')
    print('PASS byte-exact baseline rebuild and three diagnostic objects')


def recompile(base, ws, reference):
    import common26
    lab = base / '.local-build/nx26'
    original = base / 'Z60U-output/NX721J-iOS26.6.2'
    require(sha(original/'linked/kernel.macho') == R4_KERNEL, 'Wrong R4 kernel')
    result = ws/'progress'
    result.mkdir(parents=True, exist_ok=False)
    for item in ('tc','pid1'):
        shutil.copytree(original/item, result/item)
    common26.link_audit(reference, lab, output=original, snapshots=base/'inputs/NX721J-R28-install', trace=result)
    check_kernel(result, original, lab)
    return result


def check_kernel(result, original, lab):
    filename = result/'linked/kernel.macho'
    prior = json.loads((original/'linked/build-manifest.json').read_text())
    current = json.loads((result/'linked/build-manifest.json').read_text())
    require(sha(original/'linked/kernel.macho')==prior['kernel_sha256']==R4_KERNEL, 'Wrong reference')
    require(sha(filename)==current['kernel_sha256']!=R4_KERNEL,'R5 image identity')
    for name in ['profile','target','group_counts','total_objects','undefined_symbols',
                 'root_sha256','root_uuid','trust_cdhashes']:
        require(current[name]==prior[name], 'R5 changed link contract: '+name)
    for path in ['pid1/init','pid1/pid1-receipt.json','tc/original-static-23g90.bundle']:
        require(sha(result/path)==sha(original/path), 'Changed userland or cache')
    obj=json.loads((result/'objects.json').read_text())
    require(obj['display']==sha(HERE/'NX721JProgress26.inc') and obj['builder']==sha(Path(__file__)),
            'Stale diagnostic source')
    for name in ['kern_exec','systemcalls','houji_recovery26']:
        recipe,=(lab/'kernel/obj26').rglob(name+'.o.json')
        require(sha(recipe)==obj[name]['recipe'] and sha(recipe.with_suffix(''))==obj[name]['baseline'],
                'Changed original recipe or object: '+name)
    symbols=subprocess.check_output(['xcrun','nm','-n',filename],text=True)
    for label in ['_nx5_progress','_nx5_pid1_enter','_zorn26_platform_trial_start',
                  '_zorn26_boot_stage328','_zornVerifyRootReadPolicy26','_zorn26_admit_writable_ramblock']:
        require(any(line.endswith(' '+label) for line in symbols.splitlines()),'Missing '+label)
    return current['kernel_sha256']
