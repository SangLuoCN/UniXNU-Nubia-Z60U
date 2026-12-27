"""Source-only NX721J diagnostic link, independent of the ZORN peripheral set.
This checks kernel ABI and loader compatibility. It is not a phone boot package.
"""
from pathlib import Path
import argparse
import json
import os
import runpy
import shutil
import subprocess
import tempfile

import sources

HERE = Path(__file__).resolve().parent
MACHINE = 'NX721J'


def edit(path, anchor, new):
    data = path.read_text()
    if data.count(anchor) != 1:
        raise ValueError(f'{path}: expected one occurrence of {anchor!r}')
    path.write_text(data.replace(anchor, new))


def setup_machine(tree, ref):
    make = tree/'makedefs/MakeInc.def'
    edit(make, 'SUPPORTED_ARM64_MACHINE_CONFIGS = BCM2837 ',
         'SUPPORTED_ARM64_MACHINE_CONFIGS = NX721J BCM2837 ')
    edit(make, 'MACHINE_FLAGS_ARM64_BCM2837 =',
         'MACHINE_FLAGS_ARM64_NX721J = -DARM64_BOARD_CONFIG_NX721J -Xclang -target-feature -Xclang +pan\n'
         'MACHINE_FLAGS_ARM64_BCM2837 =')
    edit(make, 'filter NONE BCM2837,', 'filter NONE BCM2837 NX721J,')
    board = tree/'pexpert/pexpert/arm64'
    shutil.copyfile(HERE/'NX721J.h', board/'NX721J.h')
    edit(board/'Makefile', '\tBCM2837.h\n', '\tNX721J.h \\\n\tBCM2837.h\n')
    edit(board/'board_config.h', '#ifdef ARM64_BOARD_CONFIG_BCM2837',
         '#ifdef ARM64_BOARD_CONFIG_NX721J\n#include <pexpert/arm64/NX721J.h>\n'
         '#endif\n\n#ifdef ARM64_BOARD_CONFIG_BCM2837')
    edit(tree/'osfmk/arm64/proc_reg.h', '#elif defined (BCM2837)',
         '#elif defined (NX721J) || defined (BCM2837)')
    # Keep the compile-time TCR geometry producer paired with DarwinBoot26.
    # Do not copy a binary section, use fixed TCR values or modify the loader.
    overlay = ref/'patches/ios26-from-scratch/k80-xnu-overlay'
    unit = 'osfmk/arm64/houji_pac_config.c'
    shutil.copyfile(overlay/unit, tree/unit)
    with (tree/'osfmk/conf/files.arm64').open('a') as fp:
        fp.write('\n'+unit+' standard\n')
    edit(tree/'config/Makefile', 'filter HOUJI ZORN,', 'filter HOUJI ZORN NX721J,')
    runpy.run_path(str(HERE/'mark.py'), init_globals={'prepared_xnu': tree, 'nx_diagnostic': True})


def prepare(ref, up, out):
    tree = out/'xnu-src'
    if tree.exists():
        raise FileExistsError(tree)
    shutil.copytree(up['xnu'], tree, symlinks=True,
                    ignore=shutil.ignore_patterns('.git', '.DS_Store', 'BUILD'))
    env = dict(os.environ, GIT_CEILING_DIRECTORIES=str(out.resolve()))
    for args in [
        [up['hakios']/'kernel/xnu-12377.121.6-dada.patch'],
        ['--include=config/Makefile', ref/'patches/ios26-from-scratch/k80-xnu-delta.patch']
    ]:
        subprocess.run(['git', 'apply', '--whitespace=nowarn', *args], cwd=tree, env=env, check=True)
    setup_machine(tree, ref)
    inc = out/'kernel-support/include/os'
    inc.mkdir(parents=True)
    shutil.copyfile(up['libdispatch']/'src/firehose/firehose_types.defs', inc/'firehose_types.defs')
    result = subprocess.run(['xcrun', 'unifdef', '-DOS_FIREHOSE_SPI=1', '-DKERNEL=1',
                             up['libdispatch']/'os/firehose_buffer_private.h'], stdout=subprocess.PIPE)
    if result.returncode not in (0, 1):
        raise RuntimeError('unifdef failed')
    (inc/'firehose_buffer_private.h').write_bytes(result.stdout)


def compile_diagnostic(ref, up, out, jobs):
    k = runpy.run_path(str(ref/'scripts/build-zorn-ios26-kernel.py'))
    sdk = k['detect_sdk'](None)
    bison = k['detect_bison'](None)
    prepare(ref, up, out)
    logs = out/'logs'
    logs.mkdir(exist_ok=True)
    env = k['make_common_env'](up, out)

    def args(target):
        base = k['make_xnu_args'](up, out, sdk, bison, jobs, target=target)
        values = {'MACHINE_CONFIGS': MACHINE, 'MEMORY_SIZE': '17179869184',
                  'CFLAGS_EXTRA': ' '.join([
                      '-include', str(up['hakios']/'base/xnu-deps/hostinc/xnu_clang_compat.h'),
                      '-DNX721J_BOOT_TRACE=1', '-DARM64_BOARD_CONFIG_NX721J=1',
                      '-Wno-everything', '-ferror-limit=12', '-I'+str(out/'kernel-support/include'),
                      '-isysroot', str(sdk)])}
        return [arg.split('=', 1)[0]+'='+values[arg.split('=', 1)[0]]
                if arg.split('=', 1)[0] in values else arg for arg in base]

    k['run'](args('exporthdrs'), env=env, log=logs/'exporthdrs.log')
    if not (out/'obj26/EXPORT_HDRS/osfmk').is_dir():
        raise ValueError('No exported headers')
    # Reuse only K80's support library recipes, replacing their board defines.
    support = k['stage_support']
    original_run = support.__globals__['run']

    def support_run(cmd, **kwargs):
        clean = [x for x in cmd if x not in ('-DARM64_BOARD_CONFIG_HOUJI', '-DARM64_BOARD_CONFIG_SWEET')]
        if len(clean) != len(cmd):
            clean.insert(2, '-DARM64_BOARD_CONFIG_NX721J=1')
        return original_run(clean, **kwargs)

    try:
        support.__globals__['run'] = support_run
        support(up, out, sdk, bison, jobs)
    finally:
        support.__globals__['run'] = original_run
    print('Building DEVELOPMENT_ARM64_NX721J', flush=True)
    result = k['run'](args('all'), env=env, log=logs/'xnu.log', check=False)
    obj = out/'obj26/DEVELOPMENT_ARM64_NX721J'
    counts = {n: sum(p.suffix in ('.o', '.cpo') for p in (obj/n).rglob('*'))
              for n in ('bsd', 'osfmk', 'iokit', 'security', 'pexpert', 'libkern')}
    report = dict(machine=MACHINE, profile=sources.PROFILE, reference=sources.K80,
                  objects=counts, make_exit=result.returncode, bootable=False)
    (out/'kernel-report.json').write_text(json.dumps(report, indent=2)+'\n')
    print(report, flush=True)
    if result.returncode or not all(counts.values()):
        raise RuntimeError('Incomplete NX721J kernel build')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--jobs', type=int, default=4, choices=range(1, 9))
    opts = parser.parse_args()
    work = opts.out.resolve()
    cache = work/'sources'
    ref, pins = sources.reference(cache)
    up = sources.fetch(cache, pins, ('xnu','hakios','availability','libdispatch','libpthread'))
    out = Path(tempfile.mkdtemp(prefix='build-', dir=work))
    print('Fresh build directory', out, flush=True)
    compile_diagnostic(ref, up, out, opts.jobs)


if __name__ == '__main__':
    main()
