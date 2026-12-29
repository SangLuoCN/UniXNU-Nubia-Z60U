"""Exercise R5's linked screen routines and the unmodified K80 session check on Mac."""
import re
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

import unicorn as uc
from unicorn import arm64_const as regs


def check_session(patch, xnu):
    code = (patch/'check-session-directories.c.in').read_text()
    marker = 'int main(int argc,char **argv){assert(argc==2);umask(0);'
    assert code.count(marker)==1
    code = code.replace(marker, marker+'''
 fixture(argv[1]);owner=501;group=20;
 assert(zorn26_prepare_session_directories(&pid)==EINVAL);
 assert(zorn26_session_dir_index==1 && !created);
 retained();
 puts("PASS HFSX host fixture with UID 501 / GID 20 returns EINVAL at index 1 without creating any entry");
''')
    with tempfile.TemporaryDirectory() as tmp:
        d=Path(tmp)
        src=xnu/'EXTERNAL_HEADERS/zorn26/ZornSessionDirectories26.inc'
        assert src.read_bytes()==(patch/src.name).read_bytes()
        (d/src.name).write_bytes(src.read_bytes())
        (d/'session.c').write_text(code)
        subprocess.run(['xcrun','clang','-iquote',patch,'-std=c11','-D_DARWIN_C_SOURCE','-Wall',
                        '-Wextra','-Werror','-fsanitize=address,undefined','-fno-omit-frame-pointer',
                        d/'session.c','-o',d/'session'],check=True)
        subprocess.run([d/'session',d],check=True)


def check_display(kernel):
    raw=kernel.read_bytes()
    symbols=subprocess.check_output(['xcrun','nm','-n',kernel],text=True)
    names=dict((n,int(a,16)) for a,n in re.findall(r'(?m)^([0-9a-f]+) . (\S+)$',symbols))
    segments=[]
    at=32
    for _ in range(struct.unpack_from('<I',raw,16)[0]):
        kind,size=struct.unpack_from('<II',raw,at)
        if kind==25:
            vm,_,offset,n=struct.unpack_from('<QQQQ',raw,at+24)
            segments.append((vm,offset,n))
        at+=size
    m=uc.Uc(uc.UC_ARCH_ARM64,uc.UC_MODE_ARM)
    m.ctl_set_cpu_model(regs.UC_CPU_ARM64_MAX)
    # Relocate PC and symbol pages by the same delta. The screen retains a kernel VA.
    top=0xfffffff000000000
    page=4096
    loaded=set()
    for symbol in ['_nx5_progress','_nx5_pid1_enter','_panicReason236','_nx5_last','_vinfo',
                   '_nx5_progress.seg','_nx5_progress.rect']:
        loc=names[symbol]&-page
        if loc in loaded:continue
        loaded.add(loc);m.mem_map(loc-top,page)
        for vm,off,n in segments:
            if vm<=loc<vm+n:
                pos=off+loc-vm
                m.mem_write(loc-top,raw[pos:pos+page]);break
    captured=[]
    if '_nx6_emit' in names:
        # Host-only substitute for the separate log queue while checking pixels.
        ip=names['_nx6_emit']-top
        if (names['_nx6_emit'] & -page) not in loaded:
            m.mem_map(ip & -page,page)
        def record(machine, address, size, context):
            captured.append((machine.reg_read(regs.UC_ARM64_REG_W0),machine.reg_read(regs.UC_ARM64_REG_W1)))
            machine.reg_write(regs.UC_ARM64_REG_PC,machine.reg_read(regs.UC_ARM64_REG_LR))
        m.hook_add(uc.UC_HOOK_CODE,record,begin=ip,end=ip)
    m.mem_map(0x1f000,4096)
    m.reg_write(regs.UC_ARM64_REG_SP,0x20000)
    base=0xffff000080000000
    length=1116*4*2480
    m.mem_map(base,(length+4095)&-4096)
    m.mem_write(base,b'X'*length)
    def surface(width):
        m.mem_write(names['_vinfo']-top,struct.pack('<IIIIQ',2480,width,32,4464,base))
    def call(name,a,b=0,c=0):
        for r,v in [(regs.UC_ARM64_REG_X0,a),(regs.UC_ARM64_REG_X1,b),(regs.UC_ARM64_REG_X2,c),
                    (regs.UC_ARM64_REG_LR,0x1000)]:m.reg_write(r,v)
        try:m.emu_start(names[name]-top,0x1000,count=8000000)
        except uc.UcError:
            print('fault PC',hex(m.reg_read(regs.UC_ARM64_REG_PC)+top));raise
        assert m.reg_read(regs.UC_ARM64_REG_PC)==0x1000
    def pixels():
        masks=[63,6,91,79,102,109,125,7,127,111,119,124,57,94,121,113]
        value=0
        for d in range(6):
            bits=0
            for i,(dx,dy) in enumerate([(55,7),(102,44),(102,133),(55,177),(7,133),(7,44),(55,92)]):
                x=132+316*(d//2)+125*(d%2)+dx
                y=2148+dy
                pixel=bytes(m.mem_read(base+4*(1116*y+x),4))
                if pixel==b'\xff'*4:bits|=1<<i
                else:assert pixel==bytes([0,0,0,255])
            value=(value<<4)|masks.index(bits)
        return value
    surface(1116)
    call('_nx5_pid1_enter',5)
    assert pixels()==0xc00000
    for stage,detail,err in [(0xc2,0,0),(0xd3,0,0),(0xd4,24,0),(0xdc,0,0)]:
        call('_nx5_progress',stage,detail,err)
        assert pixels()==(stage<<16|detail<<8|err)
    call('_nx5_pid1_enter',5)
    assert pixels()==0xdd0000
    for stage,detail,err,want in [(0xe1,256,5,0xe1ff05),(0xe2,1,22,0xe20116),(0xe3,0,13,0xe3000d)]:
        m.mem_write(names['_nx5_last']-top,b'\0'*4)
        call('_nx5_progress',stage,detail,err)
        call('_nx5_progress',0xe3,255,255)
        assert pixels()==want
    m.mem_write(names['_nx5_last']-top,b'\0'*4)
    surface(1115);call('_nx5_progress',0xd0)
    assert pixels()==0xe3000d
    assert m.mem_read(base,4464*2000)==b'X'*(4464*2000)
    screen=m.mem_read(base+4464*2000,4464*480)
    for y in range(480):
        row=screen[y*4464:(y+1)*4464]
        assert row[:432]==row[-432:]==b'X'*432
    if '_nx6_emit' in names:
        assert (0xe2,22) in captured and (0xdd,0) in captured
        print('PASS R6 event handoff from real ARM64 screen routine to mock trace sink')
    print('PASS linked ARM64 progress, first PID1 syscall, staged copy, launchd return, subsequent syscall, sticky failures, bounds')


if __name__=='__main__':
    lab,ref,ws=map(Path,sys.argv[1:])
    check_session(ref/'patches/storage/ios26-unixnu-ramblock',lab/'kernel/xnu-src')
    check_display(ws/'progress/linked/kernel.macho')
