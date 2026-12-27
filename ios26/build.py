#!/usr/bin/env python3
"""Local 23G90 build for NX721J. No flashing, device access or artifact upload."""
import argparse
from pathlib import Path
import os
import sys
import json
import runpy
import shutil
import subprocess
import tempfile
import traceback

if sys.version_info < (3, 11):
    raise SystemExit('Python 3.11+ required')
sys.dont_write_bytecode = True
import inputs
import data_seed
import sources
import probe
import test_sources

HERE = Path(__file__).resolve().parent
DEFAULT_OUT = HERE.parent/'out/nx721j-23g90'


def apple():
    if sys.platform != 'darwin':
        raise SystemExit('This stage needs macOS with full Xcode and iPhoneOS SDK.')
    for tool in ('git', 'xcodebuild', 'xcrun', 'patch', 'make'):
        if not shutil.which(tool):
            raise SystemExit('Missing ' + tool)
    subprocess.run(['xcodebuild', '-version'], check=True)
    version = subprocess.check_output(['xcrun', '--sdk', 'iphoneos', '--show-sdk-version'],
                                      text=True).strip()
    if int(version.split('.')[0]) < 26:
        raise SystemExit(f'iPhoneOS SDK 26+ required, found {version}')
    print('iPhoneOS SDK', version)
    for tool in ('clang', 'clang++', 'iig', 'unifdef', 'nm'):
        subprocess.run(['xcrun', '--sdk', 'iphoneos', '--find', tool], check=True)


def bison():
    if not os.environ.get('HOST_BISON') and shutil.which('brew'):
        path = subprocess.run(['brew', '--prefix', 'bison'], text=True, capture_output=True)
        if path.returncode == 0:
            os.environ['HOST_BISON'] = str(Path(path.stdout.strip())/'bin/bison')
    exe = os.environ.get('HOST_BISON', shutil.which('bison') or 'bison')
    version = subprocess.check_output([exe, '--version'], text=True).splitlines()[0]
    if int(version.split()[-1].split('.')[0]) < 3:
        raise SystemExit('Need GNU bison 3+. Set HOST_BISON to the executable path.')
    print(version)


def compile_kernel(k, up, out, jobs):
    sdk = k['detect_sdk'](None)
    parser = k['detect_bison'](None)
    sources.prepare(k, up, out)
    k['stage_support'](up, out, sdk, parser, jobs)
    failures = []
    try:
        k['stage_storage'](up, out, sdk, jobs)
    except Exception:
        traceback.print_exc()
        failures.append('storage')
    args = k['make_xnu_args'](up, out, sdk, parser, jobs, target='all')
    flags = [i for i, arg in enumerate(args) if arg.startswith('CFLAGS_EXTRA=')]
    if len(flags) != 1 or '-DZORN_RAM_PANIC_LOG238=1' not in args[flags[0]]:
        raise ValueError('Unexpected reference build flags')
    args[flags[0]] = (args[flags[0]].replace('-DZORN_RAM_PANIC_LOG238=1', '-DZORN_RAM_PANIC_LOG238=0')
                      + ' -DARM64_BOARD_CONFIG_NX721J=1 -DNX721J_BOOT_TRACE=1')
    # These are build-host make settings. Keep the single-core ADT and runtime window separate.
    args = ['MEMORY_SIZE=17179869184' if a.startswith('MEMORY_SIZE=') else a for a in args]
    log = out/'logs/xnu.log'
    print('XNU build log', log, flush=True)
    result = k['run'](args, env=k['make_common_env'](up, out), log=log, check=False)
    obj = out/'obj26/DEVELOPMENT_ARM64_ZORN'
    counts = {n: sum(p.suffix in ('.o', '.cpo') for p in (obj/n).rglob('*'))
              for n in ('bsd', 'osfmk', 'iokit', 'security', 'pexpert', 'libkern')}
    if not all(counts.values()):
        failures.append('missing subsystem objects')
    symbols = {}
    for name, symbol in [('video_console.o', '_nx721j_boot_mark'), ('pe_init.o', '_nx721j_ufs_handoff')]:
        symbols[symbol] = any(symbol in subprocess.check_output(['xcrun', 'nm', str(p)], text=True)
                              for p in obj.rglob(name))
        if not symbols[symbol]:
            failures.append(symbol)
    errors = []
    with log.open(errors='replace') as f:
        for line in f:
            if ('error:' in line or '***' in line or 'Undefined symbols' in line) and len(errors) < 25:
                errors.append(line.strip()[:500])
    if result.returncode:
        failures.append('XNU make/link')
    report = dict(profile=sources.PROFILE, reference=sources.K80, objects=counts, symbols=symbols,
                  make_exit=result.returncode, errors=errors, failures=failures, bootable=False)
    (out/'kernel-report.json').write_text(json.dumps(report, indent=2)+'\n')
    print(json.dumps(report, indent=2))
    if failures:
        raise RuntimeError('Incomplete kernel build. See ' + str(log))
    print('Reference make completed. Native board link and boot have not been validated.')


def root(install, work, args, pid):
    for tool in ('hdiutil', 'newfs_hfs', 'ditto', 'diskutil'):
        if not shutil.which(tool):
            raise RuntimeError('Missing ' + tool)
    volumes = work/'ipsw-volumes'
    images = []
    for key, supplied in [('OS', args.os_dmg), ('Cryptex1,SystemOS', args.systemos_dmg),
                          ('Cryptex1,AppOS', args.appos_dmg)]:
        stock = Path(inputs.LOCK['components'][key]['member']).name.removesuffix('.aea')
        img = (supplied or volumes/stock).expanduser().resolve()
        if not img.is_file() or img.suffix != '.dmg' or not img.stat().st_size:
            raise FileNotFoundError('Need a mountable 23G90 image for ' + key + ': ' + str(img))
        images.append(img)
    if len(set(images)) != 3 or not pid.is_file():
        raise ValueError('Expected three distinct DMGs and a built PID 1')
    if shutil.disk_usage(work).free < (34 << 30):
        raise RuntimeError('Root stage needs space for a new 32 GiB image and temporary files')
    receipt = install['stage_build_root'](work, *images, pid)
    target = Path(receipt['root_image'])
    if target.stat().st_size != (32 << 30):
        raise ValueError('Incorrect root size')
    with target.open('rb') as f:
        for offset in (1024, (32 << 30)-1024):
            f.seek(offset)
            if f.read(4) != b'HX\x00\x05':
                raise ValueError('Bad HFSX header')
    print('PASS local reference root only. No partition layout or install plan generated.')


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('stage', choices=['doctor', 'probe', 'inputs', 'test', 'fetch', 'prepare',
                                      'kernel', 'pid1', 'data', 'root', 'all'])
    ap.add_argument('--out', default=DEFAULT_OUT, type=Path)
    ap.add_argument('--ipsw', type=Path, default=Path(os.environ.get('UNIXNU_IPSW') or
                                                    Path.home()/'Downloads'/inputs.NAME))
    ap.add_argument('--jobs', type=int, default=min(6, os.cpu_count() or 2))
    for key in ['os', 'systemos', 'appos']:
        ap.add_argument('--'+key+'-dmg', type=Path)
    a = ap.parse_args()
    s = a.stage
    if not 1 <= a.jobs <= 64:
        ap.error('--jobs must be 1..64')
    work = a.out.expanduser().resolve()
    if any(c.isspace() for c in str(work)):
        ap.error('Use --out with no spaces for XNU make')
    if s == 'doctor':
        apple()
        bison()
        print('Optional probe tools:', {t: shutil.which(t) for t in ('ld.lld', 'llvm-nm', 'llvm-objcopy')})
        return
    work.mkdir(exist_ok=True, parents=True)
    if s == 'probe':
        return probe.build(work/'probe09')
    if s == 'inputs':
        inputs.stage(a.ipsw.expanduser(), work)
        return
    if s not in ('fetch', 'test'):
        apple()
        if s in ('kernel', 'all'):
            bison()
    cache = work/'sources'
    ref, pins = sources.reference(cache)
    if s == 'test':
        return test_sources.test(ref, sources.fetch(cache, pins, ('xnu', 'hakios')), work)
    if s == 'fetch':
        sources.fetch(cache, pins)
        return
    install = runpy.run_path(str(ref/'scripts/prepare-zorn-ios26-install.py'))
    pid = work/'pid1/init'
    failures = []

    def attempt(stage, fn, *args):
        print('==', stage, '==', flush=True)
        try:
            fn(*args)
        except Exception as e:
            traceback.print_exc()
            failures.append(stage)
            print('FAILED', stage, str(e)[:500], flush=True)

    if s == 'all':
        attempt('inputs', inputs.stage, a.ipsw.expanduser(), work)
    if s in ('pid1', 'all', 'root'):
        sources.fetch(cache, pins, ('hakios',))
        attempt('pid1', install['stage_build_pid1'], cache, work, None)
    if s in ('data', 'all'):
        attempt('data', data_seed.build, install, work)
    if s in ('root', 'all') and 'pid1' not in failures and 'inputs' not in failures:
        attempt('root', root, install, work, a, pid)
    if s in ('prepare', 'kernel', 'all'):
        up = sources.fetch(cache, pins)
        k = runpy.run_path(str(ref/'scripts/build-zorn-ios26-kernel.py'))
        out = Path(tempfile.mkdtemp(prefix='build-', dir=work))
        print('Fresh build directory', out, flush=True)
        if s == 'prepare':
            attempt('prepare', sources.prepare, k, up, out)
        else:
            attempt('kernel', compile_kernel, k, up, out, a.jobs)
    if failures:
        raise SystemExit('Incomplete stages: '+', '.join(failures))


if __name__ == '__main__':
    main()
