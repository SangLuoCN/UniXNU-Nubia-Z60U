"""Check the XNU entry against the link symbol and a pinned offset in the RX segment."""
from pathlib import Path
import struct
import subprocess
from firmware26 import require, sha


def expected(previous, manifest, folder, revision):
    baseline=dict(previous,sha256=manifest['kernel_sha256'],size=manifest['kernel_bytes'])
    if revision not in ('R6','R7','R8','R9','R10'):return baseline
    kernel=Path(folder)/'linked/kernel.macho'
    require(sha(kernel)==baseline['sha256'],'changed kernel')
    syms=subprocess.check_output(['xcrun','nm','-n',kernel],text=True)
    addresses=[int(r.split()[0],16) for r in syms.splitlines() if r.endswith(' S __start')]
    require(len(addresses)==1,'no unique linked XNU __start')
    raw=kernel.read_bytes();at=32
    rx=[];pcs=[]
    for _ in range(struct.unpack_from('<I',raw,16)[0]):
        cmd,n=struct.unpack_from('<II',raw,at)
        require(8<=n<=len(raw)-at,'invalid command')
        if cmd==25 and raw[at+8:at+24].rstrip(b'\0')==b'__TEXT_EXEC':
            rx.append(struct.unpack_from('<QQQQii',raw,at+24))
        if cmd==5 and n==288:
            pcs.append(struct.unpack_from('<Q',raw,at+272)[0])
        at+=n
    require(len(rx)==1 and pcs==addresses,'thread PC differs from __start')
    start,span,off,size,maximum,initial=rx[0]
    # R4 and R5 had the same RX origin and entry offset.
    old=0xfffffff00aaf4000
    delta=start-old
    pc=pcs[0]
    require(delta in (0,0x4000) and off==0x3af0000+delta and
            pc-start==int(previous['entry'],16)-old and start<=pc<start+size<=start+span
            and size+off<=len(raw) and maximum==initial==5 and not pc%4,
            'unqualified executable layout')
    baseline['entry']=hex(pc)
    return baseline
