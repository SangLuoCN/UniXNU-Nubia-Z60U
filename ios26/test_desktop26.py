"""Offline ASan/UBSan and scalar/optimized comparison with a pinned home ATX."""
import hashlib
from pathlib import Path
import subprocess
import sys
import tempfile
import iphone_display26
import resume_cow26 as cow


def main(atx):
    assert hashlib.sha256(atx.read_bytes()).hexdigest()=='b658adaf616057a1592e77b2647cbf8675bc6447c6201e7eaf4e20a62cc16ffc'
    headers=cow.KERNEL/'xnu-src/EXTERNAL_HEADERS/zorn26'
    fb=(cow.KERNEL/'xnu-src/iokit/Kernel/MiniIOMobileFramebuffer.cpp').read_text()
    code=iphone_display26.source(fb)
    sample=code[code.index('static inline uint32_t\nblend('):code.index('#if defined(ZORN_IOS26)\nstatic inline uint64_t\nblendPixelPair')]
    sample+=code[code.index('static __attribute__((noinline)) void\nrenderFilteredSpan'):code.index('\n#endif',code.index('static void\nrenderPanelSpan'))]
    with tempfile.TemporaryDirectory() as folder:
        d=Path(folder)
        (d/'panel-under-test.inc').write_text('static void copyFilteredRow(const uint32_t *a,uint32_t *b,unsigned n){memcpy(b,a,n*4);}\n'+sample)
        for flags in [['-O1','-fsanitize=address,undefined','-fno-sanitize-recover=all'],['-O3']]:
            subprocess.run(['xcrun','clang++','-std=c++17','-DZORN_IOS26=1',*flags,'-I',d,'-I',cow.PATCH,
                '-I',cow.DRIVER.parent,'-I',headers,cow.HERE/'test_desktop26.cpp','-o',d/'test'],check=True)
            subprocess.run([d/'test',atx],check=True)


if __name__=='__main__':main(Path(sys.argv[1]))
