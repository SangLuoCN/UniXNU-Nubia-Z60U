"""Build the stand-alone EL1 probe as Mach-O, no phone or firmware required."""
from pathlib import Path
import hashlib, shutil, struct, subprocess

here = Path(__file__).resolve().parent
src = here / 'probe09'


def build(work):
    work.mkdir(exist_ok=True, parents=True)

    def call(tool, *args):
        exe = shutil.which(tool)
        if not exe:
            raise SystemExit(f'Missing {tool}. Put Homebrew llvm and lld first in PATH.')
        return subprocess.check_output([exe, *map(str, args)], cwd=work, text=True)

    # No SDK or Darwin linker flags are appropriate for this freestanding payload.
    flags = ['--target=aarch64-none-elf', '-ffreestanding', '-fpie', '-Os',
             '-fno-builtin', '-mgeneral-regs-only', '-fno-stack-protector',
             '-Wall', '-Werror', '-I', here]
    for unit in ['entry.S', 'probe.c']:
        call('clang', *flags, '-c', src / unit, '-o', unit + '.o')
    call('ld.lld', '-T', src / 'probe.ld', '--no-undefined',
         'entry.S.o', 'probe.c.o', '-o', 'probe.elf')
    call('llvm-objcopy', '-O', 'binary', 'probe.elf', 'probe.raw')
    code = (work / 'probe.raw').read_bytes()
    symbols = {p[2]: int(p[0], 16) for line in call('llvm-nm', '-n', 'probe.elf').splitlines()
               if len(p := line.split()) == 3}
    if (symbols['start'] != 0 or symbols['vectors'] != 2048 or
            not 4096 < len(code) < 16384 or call('llvm-nm', '-u', 'probe.elf').strip()):
        raise ValueError('entry, vector, size or unresolved symbol check failed')

    def segment(name, va, offset, size, perms):
        return struct.pack('<II16sQQQQIIII', 25, 72, name, va, 16384, offset, size,
                           perms, perms, 0, 0)

    va = 0xfffffff007400000
    thread = bytearray(288)
    struct.pack_into('<IIII', thread, 0, 5, 288, 6, 68)
    struct.pack_into('<Q', thread, 272, va)
    load = segment(b'__TEXT', va, 4096, len(code), 5) + segment(b'__DATA', va + 16384, 0, 0, 3) + thread
    mach = (struct.pack('<8I', 0xfeedfacf, 0x100000c, 0, 2, 3, len(load), 1, 0)
            + load).ljust(4096, b'\0') + code
    path = work / 'probe.macho'
    path.write_bytes(mach)
    print('PASS independent probe', path, hashlib.sha256(mach).hexdigest())
