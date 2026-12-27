"""Build 23G90 source objects, with no device inputs and no artifact publication.
The reference machine configuration is not an NX721J hardware image.
"""
from pathlib import Path
import os, subprocess, sys, runpy, json, traceback

def run(*args):
    subprocess.run([str(x) for x in args],check=True)

def pinned(path,url,revision):
    path.mkdir(parents=True,exist_ok=False)
    run('git','-C',path,'init','--quiet')
    run('git','-C',path,'fetch','--quiet','--depth=1',url,revision)
    run('git','-C',path,'checkout','--quiet','--detach','FETCH_HEAD')
    if subprocess.check_output(['git','-C',path,'rev-parse','HEAD']).decode().strip()!=revision:
        raise RuntimeError('source revision mismatch')

def main(work):
    ref=work/'UniXNU-zorn'
    out=work/'build'
    sources=work/'sources'
    out.mkdir(parents=True,exist_ok=False)
    pinned(ref,'https://github.com/kerrinz/UniXNU-zorn.git','5dcfaf8675d7f7a7b390c3e0f3d5b91f9bf3a8ee')
    k=runpy.run_path(str(ref/'scripts/build-zorn-ios26-kernel.py'))
    pins=json.loads(k['UPSTREAMS_FILE'].read_text())
    if pins['os_profile']!='ios-26.6.2-23G90' or pins['upstreams']['xnu']['commit']!='ac9718fb1af618d5ce8678d0dc6e8a58f252216f':
        raise ValueError('wrong kernel or profile')
    sdk=k['detect_sdk'](None)
    bison=k['detect_bison'](None)
    jobs=min(4,os.cpu_count() or 2)
    up=k['resolve_upstreams'](sources,work/'UniXNU')
    k['stage_prepare'](up,out)
    source=out/'xnu-src'
    runpy.run_path(str(Path(__file__).with_name('mark.py')),init_globals={'prepared_xnu':source})
    # No IPSW, device dumps or proprietary board assets are supplied to CI.
    failures=[]
    def attempt(label,fn,*args):
        try:
            fn(*args)
        except Exception:
            traceback.print_exc()
            failures.append(label)
        else:
            print('PASS',label)
    install=runpy.run_path(str(ref/'scripts/prepare-zorn-ios26-install.py'))
    attempt('reference PID1',install['stage_build_pid1'],sources,out/'install',str(sdk))
    k['stage_support'](up,out,sdk,bison,jobs)
    attempt('IOStorageFamily',k['stage_storage'],up,out,sdk,jobs)
    args=k['make_xnu_args'](up,out,sdk,bison,jobs,target='all')
    for i,arg in enumerate(args):
        if arg.startswith('CFLAGS_EXTRA='):
            args[i]=arg.replace('-DZORN_RAM_PANIC_LOG238=1','-DZORN_RAM_PANIC_LOG238=0')+' -DARM64_BOARD_CONFIG_NX721J=1 -DNX721J_BOOT_TRACE=1'
    log=out/'logs/xnu.log'
    res=k['run'](args,env=k['make_common_env'](up,out),log=log,check=False)
    obj=out/'obj26/DEVELOPMENT_ARM64_ZORN'
    print('Objects by subsystem', {sub:sum(p.suffix in ('.o','.cpo') for p in (obj/sub).rglob('*')) for sub in ['bsd','osfmk','iokit','security','pexpert','libkern']})
    diagnostics=[l for l in log.read_text(errors='replace').splitlines() if 'error:' in l or '***' in l or 'Undefined symbols' in l]
    for line in diagnostics[:18]:
        print(line[:450])
    for line in log.read_text(errors='replace').splitlines()[-12:]:
        print(line[:450])
    traced=[*obj.rglob('video_console.o')]
    if not traced or not any('_nx721j_boot_mark' in subprocess.check_output(['xcrun','nm',str(p)],text=True) for p in traced):
        failures.append('missing NX721J trace symbol')
    if res.returncode: failures.append('XNU make/link')
    if failures: raise SystemExit('Not bootable. Incomplete stages: '+', '.join(failures))
    print('Reference XNU built. Board integration and boot not evaluated.')

if __name__=='__main__':
    main(Path(sys.argv[1]).resolve())
