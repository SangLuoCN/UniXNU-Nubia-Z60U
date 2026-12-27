"""Exercise only source injection (no SDK, no build) on pinned open sources."""
import json, runpy, shutil, subprocess, tempfile
from pathlib import Path


def test(ref, up, dest):
    import platform
    here = Path(__file__).resolve().parent
    names = {s['source'] for s in json.loads((here / 'stages.json').read_text())}
    names.add('osfmk/console/video_console.c')
    delta = ref / 'patches/ios26-from-scratch'
    with tempfile.TemporaryDirectory(dir=dest) as tmp:
        d = Path(tmp)
        subprocess.run(['git', 'init', '-q'], cwd=d, check=True)
        for n in names:
            (d/n).parent.mkdir(exist_ok=True, parents=True)
            shutil.copyfile(up['xnu']/n, d/n)
        for p in (up['hakios'] / 'kernel/xnu-12377.121.6-dada.patch', delta/'k80-xnu-delta.patch'):
            subprocess.run(['git', '-c', 'core.autocrlf=false', 'apply', '--whitespace=nowarn',
                            *['--include='+n for n in sorted(names)], str(p)], cwd=d, check=True)
        for n in names:
            path = delta / 'k80-xnu-overlay' / n
            if path.is_file():
                shutil.copyfile(path, d/n)
        runpy.run_path(str(here/'mark.py'), init_globals={'prepared_xnu': d})
        pe = (d/'pexpert/arm/pe_init.c').read_text()
        if not (pe.index('NX721J_MARK(22);') < pe.index('nx721j_ufs_handoff();')
                < pe.index('InitIOKit(PE_state.deviceTreeHead);')):
            raise ValueError('unexpected survey hook')
        print('PASS layered XNU sources and UFS hook')
        # Compile the actual memory header selected by mark.py. The isolated
        # host adapter supplies a mock VM_WIMG_IO and cannot catch missing bits.
        include = pe.split('#include "nx721j_ufs.h"', 1)[0].rstrip().splitlines()[-1]
        if include != '#include <vm/memory_types.h>':
            raise ValueError('expected the XNU machine-independent VM memory header')
        clang = ['xcrun', '--sdk', 'macosx', 'clang'] if platform.system() == 'Darwin' else ['clang']
        if platform.system() == 'Darwin' or shutil.which('clang'):
            subprocess.run([*clang, '-target', 'arm64e-apple-ios26', '-DKERNEL_PRIVATE=1',
                            '-ffreestanding', '-fsyntax-only', '-x', 'c',
                            '-I', str(up['xnu']/'osfmk'), '-I', str(up['xnu']/'pexpert'), '-'],
                           input=include+'\n_Static_assert(VM_WIMG_IO == 7, "VM_WIMG_IO");\n',
                           text=True, check=True)
            print('PASS arm64e VM_WIMG_IO from XNU memory headers')
        if platform.system() == 'Darwin':
            subprocess.run(['xcrun', '--sdk', 'macosx', 'clang', '-std=c11', '-O2', '-Wall',
                            '-Werror', str(here/'test_adapter.c'), '-o', str(d/'test')], check=True)
            subprocess.run([str(d/'test')], check=True)
            print('PASS mock UFS handoff adapter on', platform.machine())
