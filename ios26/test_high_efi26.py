"""Run the compiled AArch64 embedded driver through high RAM registration on a host."""

import argparse
import hashlib
import json
import re
import runpy
import struct
import zlib
from pathlib import Path

import pefile
import unicorn as uc
from unicorn import arm64_const as reg

BASE = 0x100000
DTB = 0xB500C000
FAT = 0xA8311000
BOX = 0xA7601000
LO = 0x8C0000000
SIZE = 0x220000000
ST, BS, DS, CFG, HOBS = [0x200000 + i * 0x1000 for i in range(5)]
CRC, GET, ADD, SET, DISK, EXIT, ALLOC = [0x210000 + i * 16 for i in range(7)]
L1, L2 = 0x250000, 0x251000


def execute(driver, symbols, tree, payload, case):
    pe = pefile.PE(data=driver)
    em = uc.Uc(uc.UC_ARCH_ARM64, uc.UC_MODE_ARM)
    pe.relocate_image(BASE)
    em.mem_map(BASE, 0x300000)
    em.mem_write(BASE, pe.get_memory_mapped_image())
    em.mem_map(BOX, 4096)
    em.mem_map(DTB, 0x200000)
    em.mem_map(FAT, len(payload))
    em.mem_write(DTB, tree)
    em.mem_write(FAT, payload)

    def guid(name):
        return bytes(em.mem_read(BASE + symbols[name], 16))

    def put(addr, fmt, *values):
        em.mem_write(addr, struct.pack("<" + fmt, *values))

    put(ST + 0x58, "4Q", ST + 0x800, BS, 2, CFG)
    put(CFG, "16sQ16sQ", guid("gEfiHobListGuid"), HOBS, guid("gEfiDxeServicesTableGuid"), DS)
    put(
        HOBS,
        "HHI16sQHHI",
        4,
        32,
        0,
        guid("gSiliciumEntryArgHobGuid"),
        DTB if case != "bad_x0" else FAT,
        0xFFFF,
        8,
        0,
    )
    put(BS + 0x28, "Q", ALLOC)
    put(BS + 0x158, "Q", CRC)
    put(BS + 0x148, "Q", DISK)
    put(DS + 0x18, "Q", ADD)
    put(DS + 0x38, "QQ", GET, SET)
    with_watchdog = "ArmCallSmc" in symbols
    watchdog = []
    if case == "missing_marker":
        payload = payload[:0x180] + bytes(16) + payload[0x190:]
        em.mem_write(FAT + 0x180, bytes(16))
    crc = zlib.crc32(payload)
    if case == "bad_crc":
        crc ^= 1
    put(BOX, "8sQQII", b"NX72PLD1", FAT, len(payload), crc, crc ^ 0xFFFFFFFF)
    trace = []
    stages = []

    # The compiler specializes ArmSetMemoryAttributes for this one window.
    # Execute its real page-table builder. Only system registers, TLB and
    # external firmware services are supplied by this host model.
    simulated = {
        "ArmReadCurrentEL": 4,
        "ArmGetTCR": 28,
        "ArmGetTTBR0BaseAddress": L1,
        "ArmMmuEnabled": 1,
        "ArmUpdateTranslationTableEntry": 0,
    }
    registers = {BASE + symbols[k]: v for k, v in simulated.items()}

    def entry(m, addr, size, data):
        a, b, c, d = [m.reg_read(reg.UC_ARM64_REG_X0 + i) for i in range(4)]
        rc = 0
        if addr == CRC:
            assert a == FAT and b == len(payload)
            put(c, "I", zlib.crc32(payload))
            trace.append("crc")
        elif with_watchdog and addr == BASE + symbols["ArmCallSmc"]:
            fid, x, y = struct.unpack("<3Q", m.mem_read(a, 24))
            watchdog.append((fid, x, y))
            if fid == 0x84000009:
                assert case == "watchdog_error"
                stages.append("reset")
                m.emu_stop()
                return
            # This hook models only the external monitor, not the driver's decisions.
            assert fid in (0x86000005, 0x86000006, 0x86000007, 0x86000008)
            error = case == "watchdog_error" and fid == 0x86000008
            put(a, "3Q", int(error), 1, 0)
            rc = a
        elif addr == GET:
            assert a == LO
            occupied = case == "busy"
            if "set" in trace:
                put(b, "QQQQI", LO, SIZE, 15, 8, 2)
            else:
                put(b, "QQQQI", LO, SIZE, 0, 0, int(occupied))
            trace.append("get")
        elif addr in registers:
            rc = registers[addr]
        elif addr == ALLOC:
            assert (a, b, c) == (0, 4, 1)
            put(d, "Q", L2)
        elif addr == BASE + symbols["UpdateRegionMappingRecursive"]:
            if "map" not in trace:
                assert (a, b, d) == (LO, LO + SIZE, L1)
                trace.append("map")
                if case == "mmu_error":
                    rc = (1 << 63) | 7
                else:
                    return
            else:
                return
        elif addr == ADD:
            assert (a, b, c, d) == (2, LO, SIZE, 15)
            blocks = struct.unpack("<512Q", m.mem_read(L1, 4096))
            assert [i for i, v in enumerate(blocks) if v] == list(range(35, 44))
            for i in range(35, 43):
                assert blocks[i] >> 30 == i and blocks[i] & 3 == 1
            assert blocks[43] & ~4095 == L2 and blocks[43] & 3 == 3
            tail = struct.unpack("<512Q", m.mem_read(L2, 4096))
            assert [i for i, v in enumerate(tail) if v] == list(range(256))
            assert all((tail[i] >> 21) == (43 * 512 + i) and tail[i] & 3 == 1 for i in range(256))
            trace.append("add")
        elif addr == SET:
            assert (a, b, c) == (LO, SIZE, 8)
            trace.append("set")
        elif addr == DISK:
            trace.append("disk")
            m.emu_stop()
            return
        elif addr == BASE + symbols["Report"]:
            stages.append(a)
            m.emu_stop()
            return
        elif addr == BASE + symbols["DebugAssert"]:
            raise AssertionError(f"firmware assertion at line {b}")
        elif addr == EXIT:
            raise AssertionError("early return")
        else:
            assert addr == BASE + symbols["DebugPrint"]
        m.reg_write(reg.UC_ARM64_REG_X0, rc)
        m.reg_write(reg.UC_ARM64_REG_PC, m.reg_read(reg.UC_ARM64_REG_LR))

    for a in (
        [CRC, GET, ADD, SET, DISK, EXIT, ALLOC]
        + list(registers)
        + ([BASE + symbols["ArmCallSmc"]] if with_watchdog else [])
        + [
            BASE + symbols[n]
            for n in ("Report", "DebugAssert", "DebugPrint", "UpdateRegionMappingRecursive")
        ]
    ):
        em.hook_add(uc.UC_HOOK_CODE, entry, begin=a, end=a)
    em.reg_write(reg.UC_ARM64_REG_SP, 0x3FF000)
    em.reg_write(reg.UC_ARM64_REG_LR, EXIT)
    em.reg_write(reg.UC_ARM64_REG_X0, 0x5000)
    em.reg_write(reg.UC_ARM64_REG_X1, ST)
    try:
        em.emu_start(BASE + pe.OPTIONAL_HEADER.AddressOfEntryPoint, 0, timeout=20000000, count=0)
    except uc.UcError as e:
        raise RuntimeError((case, trace, hex(em.reg_read(reg.UC_ARM64_REG_PC) - BASE), str(e))) from e
    good = ["crc", "get", "map", "add", "set", "get", "disk"]
    expected = {
        "live": (good, []),
        "missing_marker": (good[:1], [16]),
        "watchdog_error": (good[:1], ["reset"]),
        "busy": (good[:2], [12]),
        "bad_crc": (good[:1], [4]),
        "bad_x0": (good[:1], [10]),
        "bad_fdt": (good[:1], [11]),
        "mmu_error": (good[:3], [13]),
    }
    assert (trace, stages) == expected[case], (case, trace, stages, hex(em.reg_read(reg.UC_ARM64_REG_PC)))
    assert not any(em.mem_read(BOX, 8))
    if with_watchdog:
        expected_wdt = [
            (0x86000006, 0, 0),
            (0x86000005, 2, 0),
            (0x86000008, 60000, 65000),
            (0x86000007, 0, 0),
            (0x86000005, 3, 0),
            (0x86000006, 0, 0),
        ]
        if case in ("missing_marker", "bad_crc"):
            expected_wdt = []
        elif case == "watchdog_error":
            expected_wdt = expected_wdt[:3] + [(0x84000009, 0, 0)]
        assert watchdog == expected_wdt, (watchdog, expected_wdt)
    print("PASS", case, trace, stages or "FAT publication reached", flush=True)
    return {"case": case, "calls": trace, "stop": stages or ["publish_disk"]}


def darwin(image, symbols, base, requested, scenario):
    """Execute linked AllocateWindow and GetMap with services backed by host memory."""
    binary = pefile.PE(data=image)
    em = uc.Uc(uc.UC_ARCH_ARM64, uc.UC_MODE_ARM)
    binary.relocate_image(BASE)
    em.mem_map(BASE, 0x300000)
    em.mem_write(BASE, binary.get_memory_mapped_image())
    kernel, address, mapbuf = 0x230000, 0x231000, 0x232000

    def put(addr, fmt, *values):
        em.mem_write(addr, struct.pack("<" + fmt, *values))

    def get(addr):
        return struct.unpack("<Q", em.mem_read(addr, 8))[0]

    # 64 40-byte SEGMENTs, UINTN Count, UINT64 Base, as in DarwinBootImage.h.
    put(kernel + 64 * 40 + 8, "Q", base)
    put(BASE + symbols["gBS"], "Q", BS)
    put(BS + 0x28, "Q", ALLOC)
    put(BS + 0x38, "Q", GET)
    mib = 1 << 20
    rows = [(0xB8000000, 442 * mib)]
    if scenario == "registered":
        rows.append((LO, SIZE))
    if scenario == "loaded":
        rows.extend([(LO + 5 * (1 << 30), SIZE - 5 * (1 << 30) - 320 * mib), (LO, 5 * (1 << 30))])
    if scenario == "split":
        rows.extend([(LO, 4 << 30), (LO + (4 << 30) + 4096, SIZE - (4 << 30) - 4096)])
    table = b"".join(struct.pack("<I4xQQQQQ", 7, pa, 0, n // 4096, 8, 0) for pa, n in rows)
    issued = []

    def entry(m, addr, size, data):
        a, b, c, d, e = [m.reg_read(reg.UC_ARM64_REG_X0 + i) for i in range(5)]
        rc = 0
        if addr == GET:
            capacity = get(a)
            put(a, "Q", len(table))
            put(c, "Q", 23)
            put(d, "Q", 48)
            put(e, "I", 1)
            if capacity < len(table) or not b:
                rc = (1 << 63) | 5
            else:
                assert b == mapbuf
                m.mem_write(b, table)
        elif addr == ALLOC:
            assert (a, b, c) == (2, 1, requested // 4096)
            assert get(d) == LO and get(d) + requested <= LO + SIZE
            issued.append(get(d))
        elif addr == BASE + symbols["AllocatePool"]:
            rc = mapbuf
        elif addr == EXIT:
            m.emu_stop()
            return
        m.reg_write(reg.UC_ARM64_REG_X0, rc)
        m.reg_write(reg.UC_ARM64_REG_PC, m.reg_read(reg.UC_ARM64_REG_LR))

    for a in [ALLOC, GET, EXIT] + [
        BASE + symbols[n] for n in ("AllocatePool", "FreePool", "DiagDraw", "UnicodeSPrint")
    ]:
        em.hook_add(uc.UC_HOOK_CODE, entry, begin=a, end=a)
    em.reg_write(reg.UC_ARM64_REG_SP, 0x3FF000)
    em.reg_write(reg.UC_ARM64_REG_LR, EXIT)
    em.reg_write(reg.UC_ARM64_REG_X0, kernel)
    em.reg_write(reg.UC_ARM64_REG_X1, requested)
    em.reg_write(reg.UC_ARM64_REG_X2, address)
    em.emu_start(BASE + symbols["AllocateWindow"], 0, timeout=10000000, count=1000000)
    rc = em.reg_read(reg.UC_ARM64_REG_X0)
    ok = scenario in ("registered", "loaded")
    assert em.reg_read(reg.UC_ARM64_REG_PC) == EXIT
    assert (rc, get(address), issued) == ((0, LO, [LO]) if ok else ((1 << 63) | 9, 0, [])), (
        rc,
        issued,
        scenario,
    )
    print("PASS ARM64 AllocateWindow", scenario, hex(rc), hex(get(address)), requested, flush=True)
    return {"case": scenario, "efi_status": hex(rc), "address": hex(get(address)), "bytes": requested}


def read_map(path):
    return {
        name: int(addr, 16)
        for addr, name in re.findall(
            r"^([0-9a-fA-F]+)\s+00000000\s+0\s+(\w+)$", path.read_text(), re.MULTILINE
        )
    }


def check_bootshim(blob, tree):
    # Model a Linux-style ABL entry and stop at the SEC branch.
    shim_addr = FAT - 0x301000
    em = uc.Uc(uc.UC_ARCH_ARM64, uc.UC_MODE_ARM)
    em.mem_map(0xA7100000, 0x300000)
    em.mem_map(BOX, 4096)
    em.mem_map(shim_addr, 0x301000)
    em.mem_map(DTB, 0x200000)
    em.mem_write(shim_addr, blob[:0x301000])
    em.mem_write(DTB, tree)
    em.reg_write(reg.UC_ARM64_REG_X0, DTB)
    em.emu_start(shim_addr, 0xA7100000, timeout=10000000)
    assert em.reg_read(reg.UC_ARM64_REG_PC) == 0xA7100000 and em.reg_read(reg.UC_ARM64_REG_X0) == DTB
    assert em.mem_read(0xA7100000, 0x300000) == blob[4096:0x301000]
    assert em.mem_read(DTB, len(tree)) == tree
    crc = zlib.crc32(blob[0x301000:])
    assert struct.unpack("<8sQQII", em.mem_read(BOX, 32)) == (
        b"NX72PLD1",
        FAT,
        len(blob) - 0x301000,
        crc,
        crc ^ 0xFFFFFFFF,
    )
    print("PASS packaged BootShim preserves x0, relocates FD intact and publishes FAT metadata")


def recovery_iomem(path):
    system = False
    for entry in path.read_text().splitlines():
        span, kind = entry.strip().split(" : ", 1)
        start, last = (int(n, 16) for n in span.split("-"))
        if kind == "System RAM":
            system = system or start <= LO and last >= LO + SIZE - 1
        else:
            assert last < LO or start >= LO + SIZE, entry
    assert system
    print(
        "PASS qualified span contained in Recovery System RAM, no intersection with recorded reservations"
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("image", "linkmap", "dtb", "payload", "output"):
        p.add_argument(name, type=Path)
    p.add_argument("--darwin-map", type=Path, required=True)
    p.add_argument("--iomem", type=Path, required=True)
    p.add_argument("--uefi", type=Path, required=True)
    a = p.parse_args()
    if not __debug__:
        raise SystemExit("Run verification without Python optimization")
    symbols = read_map(a.linkmap)
    image = a.image.read_bytes()
    tree = a.dtb.read_bytes()
    payload = a.payload.read_bytes()
    boot = json.loads((a.payload.parent / "verified.json").read_text())
    raw = (a.payload.parent / "boot.img").read_bytes()
    assert hashlib.sha256(raw).hexdigest() == boot["boot_sha256"]
    blob = zlib.decompress(raw[4096 : 4096 + struct.unpack_from("<I", raw, 8)[0]], 31)
    assert blob[0x301000:] == payload
    loader = (a.image.parent / "DarwinBoot26.efi").read_bytes()
    volume = runpy.run_path(str(a.uefi / "scripts/nx721j_embedded.py"))["fvmain"](blob[4096:0x301000])
    assert volume.count(image) == 1 and volume.count(loader) == 1
    recovery_iomem(a.iomem)
    check_bootshim(blob, tree)
    results = []
    cases = ["live", "busy", "bad_x0", "bad_crc", "bad_fdt", "mmu_error"]
    if "ArmCallSmc" in symbols:
        cases.extend(["missing_marker", "watchdog_error"])
    for case in cases:
        dt = bytes(4) + tree[4:] if case == "bad_fdt" else tree
        results.append(execute(image, symbols, dt, payload, case))
    adt = (a.payload.parent / "kernel.macho.adt").read_bytes()
    offset = adt.index(b"darwinboot-memory-size\0")
    length, requested = struct.unpack_from("<IQ", adt, offset + 32)
    assert length == 8 and requested == 8 << 30
    boot = json.loads((a.payload.parent / "verified.json").read_text())
    base = int(boot["kernel"]["base"], 16)
    loader = (a.image.parent / "DarwinBoot26.efi").read_bytes()
    for case in ("previous", "registered", "loaded", "split"):
        results.append(darwin(loader, read_map(a.darwin_map), base, requested, case))
    a.output.write_text(json.dumps(results, indent=2) + "\n")


if __name__ == "__main__":
    main()
