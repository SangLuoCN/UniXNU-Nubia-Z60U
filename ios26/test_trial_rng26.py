"""Host protocol integration, using the built ARM64 provider and simulated monitor responses."""

import os
import struct
import sys
import uuid
from pathlib import Path

import pefile
import unicorn as uc
from unicorn import arm64_const as reg

from test_high_efi26 import read_map

BASE = 0x100000
ST, BS, DS, LOADED, POOL, DEST, RETURN, ALLOC, HANDLE, INSTALL, FREE = range(0x200000, 0x20B000, 0x1000)
RNG = uuid.UUID("3152bca5-eade-433d-862e-c01cdc291f44").bytes_le


def scenario(efi, sym, mode):
    pe = pefile.PE(str(efi))
    em = uc.Uc(uc.UC_ARCH_ARM64, uc.UC_MODE_ARM)
    em.mem_map(BASE, 0x300000)
    pe.relocate_image(BASE)
    em.mem_write(BASE, pe.get_memory_mapped_image())

    def put(addr, *args):
        em.mem_write(addr, struct.pack("<" + "Q" * len(args), *args))

    def get(addr):
        return struct.unpack("<Q", em.mem_read(addr, 8))[0]

    put(ST + 0x58, DS, BS)
    for offset, fn in [(0x40, ALLOC), (0x48, FREE), (0x98, HANDLE), (0x148, INSTALL)]:
        put(BS + offset, fn)
    installs = []
    sizes = []
    funcs = ["DebugPrint", "DebugAssert", "ArmReadIdAA64Isar0Reg", "ArmMonitorCall"]

    def call(m, addr, size, data):
        a, b, c, d = [m.reg_read(reg.UC_ARM64_REG_X0 + i) for i in range(4)]
        rc = 0
        if addr == RETURN:
            m.emu_stop()
            return
        if addr == HANDLE:
            assert bytes(m.mem_read(b, 16)) == uuid.UUID("5b1b31a1-9562-11d2-8e3f-00a0c969723b").bytes_le
            put(c, LOADED)
        elif addr == ALLOC:
            assert b <= 4096
            put(c, POOL)
        elif addr == INSTALL:
            assert bytes(m.mem_read(b, 16)) == RNG and d == 0
            installs.append(c)
        elif addr == BASE + sym["ArmReadIdAA64Isar0Reg"]:
            rc = 0
        elif addr == BASE + sym["ArmMonitorCall"]:
            fid = get(a)
            if fid == 0x80000000:
                put(a, 0x10003)
            elif fid == 0x84000050:
                put(a, 0xFFFFFFFF if mode == "absent" else 0x10000)
            elif fid == 0x84000051:
                put(a, 0)
            elif fid == 0x84000052:
                put(a, 0xFFFFFFFF)
            elif fid == 0xC4000053:
                sizes.append(get(a + 8))
                if mode == "empty" and len(sizes) == 2:
                    put(a, 0xFFFFFFFD, 0, 0, 0)
                else:
                    put(a, 0, *struct.unpack("<3Q", os.urandom(24)))
            else:
                raise ValueError("Unexpected simulated firmware service")
            rc = a
        elif addr == BASE + sym["DebugAssert"]:
            raise AssertionError("EFI provider assertion")
        else:
            assert addr in [BASE + sym["DebugPrint"], FREE]
        m.reg_write(reg.UC_ARM64_REG_X0, rc)
        m.reg_write(reg.UC_ARM64_REG_PC, m.reg_read(reg.UC_ARM64_REG_LR))

    for addr in [RETURN, HANDLE, ALLOC, FREE, INSTALL] + [BASE + sym[n] for n in funcs]:
        em.hook_add(uc.UC_HOOK_CODE, call, begin=addr, end=addr)

    def run(entry, *args):
        em.reg_write(reg.UC_ARM64_REG_LR, RETURN)
        em.reg_write(reg.UC_ARM64_REG_SP, 0x3FF000)
        for i, arg in enumerate(args):
            em.reg_write(reg.UC_ARM64_REG_X0 + i, arg)
        em.emu_start(entry, 0, timeout=3000000, count=500000)
        assert em.reg_read(reg.UC_ARM64_REG_PC) == RETURN
        return em.reg_read(reg.UC_ARM64_REG_X0)

    status = run(BASE + pe.OPTIONAL_HEADER.AddressOfEntryPoint, 0x5000, ST)
    if mode == "absent":
        assert not installs and status
        print("PASS absent RNDR and firmware TRNG: no RNG protocol advertised")
        return
    assert len(installs) == 1 and status == 0
    p = installs[0]
    addr = get(p + 8)
    assert addr == BASE + sym["RngGetRNG"]
    em.mem_write(DEST, b"\xa5" * 96)
    status = run(addr, p, 0, 80, DEST + 8)
    assert em.mem_read(DEST, 8) == em.mem_read(DEST + 88, 8) == bytes([165]) * 8
    if mode == "empty":
        assert status == (1 << 63) | 6 and not any(em.mem_read(DEST + 8, 80)) and sizes == [192, 192]
        print("PASS simulated firmware exhaustion: EFI_NOT_READY and full buffer cleared")
    else:
        assert status == 0 and sizes == [192, 192, 192, 64]
        assert all(any(em.mem_read(DEST + 8 + i, 16)) for i in range(0, 80, 16))
        print(
            "PASS built RngDxe publishes EFI_RNG_PROTOCOL and completes DarwinBoot's 80-byte default request"
        )
    em.mem_write(DEST, bytes(96))


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without Python optimization")
    for case in ("absent", "empty", "available"):
        scenario(Path(sys.argv[1]), read_map(Path(sys.argv[2])), case)
