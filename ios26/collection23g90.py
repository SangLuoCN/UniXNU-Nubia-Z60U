"""Validate NX721J member placement against the actual DarwinBoot parser.

Only projected Mach-O metadata is passed to the loader test. There are no
executable bytes or runnable images in the test buffer.
"""

import ctypes
import struct
import subprocess
import tempfile
import uuid
from pathlib import Path

from native_trust26 import check, digest

HERE = Path(__file__).resolve().parent
SEG, THREAD, UUID, FIXUPS, MEMBER = 0x19, 5, 0x1B, 0x80000034, 0x80000035
KERNEL = "com.apple.kernel"
P = struct.pack
put = struct.pack_into


def getid(image):
    rows = [p for cmd, p, n in image.commands if cmd == UUID and n == 24]
    check(len(rows) == 1, "member must have one UUID")
    return str(uuid.UUID(bytes=image.data[rows[0] + 8 : rows[0] + 24]))


def segment_owner(plan, address, size):
    owners = [
        s
        for s in plan.roots.values()
        if s["va"] <= address and address + size <= s["va"] + s["size"]
    ]
    check(size > 0 and len(owners) == 1, "nonunique or empty member mapping")
    return owners[0]


def place_segment(plan, segment, blob, kernel):
    """Map file-backed ranges, preserving the outer collection's protections."""
    key = segment["name"]
    size, data_size = segment["size"], segment["filesize"]
    check(data_size <= size, "segment length")
    if not size:
        check(kernel, "empty donor segment")
        return False
    new_va = plan.placements[key] if kernel else segment["va"]
    delta = new_va - segment["va"]
    target = segment_owner(plan, new_va, size)
    begin = target["fileoff"] + new_va - target["va"]
    shift = begin - segment["fileoff"]
    check(
        not data_size or begin + data_size <= target["fileoff"] + target["filesize"],
        "segment overflow",
    )
    if not kernel:
        check(
            shift == plan.prefix and target["name"] in (key, "__PRELINK_TEXT"),
            "donor file offset mismatch",
        )
    put("<Q", blob, 24, new_va)
    put("<Q", blob, 40, begin if data_size else 0)
    maxp, prot, count = struct.unpack_from("<III", blob, 56)
    outer = tuple(plan.protection[target["name"]])
    tightened = False
    if (maxp & ~outer[0]) or (prot & ~outer[1]):
        check(
            not kernel
            and key == target["name"] == "__DATA_CONST"
            and (maxp, prot) == (3, 3)
            and outer == (1, 1),
            "invalid protection mismatch",
        )
        put("<II", blob, 56, 1, 1)
        tightened = True
    check(72 + count * 80 == len(blob), "bad section count")
    for pos in range(72, len(blob), 80):
        old, length, offset = struct.unpack_from("<QQI", blob, pos + 32)
        check(
            segment["va"] <= old <= old + length <= segment["va"] + size,
            "section VM bounds",
        )
        put("<Q", blob, pos + 32, old + delta)
        if offset:
            check(
                segment["fileoff"]
                <= offset
                <= offset + length
                <= segment["fileoff"] + data_size,
                "section backing bounds",
            )
            check(offset - segment["fileoff"] == old - segment["va"], "section delta")
            put("<I", blob, pos + 48, offset + shift)
        check(
            not struct.unpack_from("<I", blob, pos + 56)[0],
            "unexpected section relocations",
        )
    return tightened


def _header(image, commands):
    hdr = bytearray(image.data[image.at : image.at + 32])
    put("<II", hdr, 16, len(commands), sum(map(len, commands)))
    return hdr + b"".join(commands)


def _member(name, va, offset):
    text = name.encode("ascii") + b"\0"
    n = (len(text) + 7) & ~7
    return P("<IIQQII", MEMBER, 32 + n, va, offset, 32, 0) + text.ljust(n, b"\0")


def project(plan, placed, native, names):
    from kc_image import Image

    buf = bytearray(plan.size)
    outer = []
    for key, s in plan.roots.items():
        label = "__NX_LAST_CONST" if key == "NX__LASTDATA_CONST" else key
        check(len(label.encode()) <= 16, "long segment label")
        outer.append(
            P(
                "<II16s4Q4I",
                SEG,
                72,
                label.encode(),
                s["va"],
                s["size"],
                s["fileoff"],
                s["filesize"],
                *plan.protection[key],
                0,
                0,
            )
        )
    records = {}
    marks = []
    for name in [KERNEL, *sorted(names)]:
        kernel = name == KERNEL
        image = native if kernel else Image(placed.data, placed.entries[name][1])
        header_va = plan.placements["__TEXT"] if kernel else image.base
        offset = header_va - native.base
        check(kernel or offset == image.at + plan.prefix, "member header mismatch")
        commands = []
        tightened = 0
        segments = {s["command_offset"]: s for s in image.segments}
        for cmd, at, n in image.commands:
            raw = bytearray(image.data[at : at + n])
            if cmd == SEG:
                seg = segments[at]
                if place_segment(plan, seg, raw, kernel):
                    marks.append(offset + 32 + sum(map(len, commands)))
                    tightened += 1
            elif cmd == THREAD:
                check(kernel and n == 288, "unexpected thread command")
                (pc,) = struct.unpack_from("<Q", raw, 272)
                put("<Q", raw, 272, plan.translate(pc))
                outer.append(raw)
            elif cmd != UUID:
                # Linkedit and symbols are not part of this header-only test.
                continue
            commands.append(raw)
        header = _header(image, commands)
        check(
            len(header) <= image.segments[0]["filesize"]
            and not any(buf[offset : offset + len(header)]),
            "member header overlap",
        )
        buf[offset : offset + len(header)] = header
        outer.append(_member(name, header_va, offset))
        records[name] = {
            "uuid": getid(image),
            "tightened_const": tightened,
            "mapped_segments": sum(bool(s["size"]) for s in image.segments),
        }
    # Use a real v0 empty starts directory in the reserved read-only header range.
    # No code or pointer chains are copied into the structural test.
    count = len(plan.roots)
    table = (
        P("<7I", 0, 28, 32 + 4 * count, 32 + 4 * count, 0, 1, 0)
        + P("<I", count)
        + bytes(count * 4)
    )
    pos = plan.roots["__TEXT"]["filesize"] - len(table)
    outer.append(P("<4I", FIXUPS, 16, pos, len(table)))
    main = _header(placed, outer)
    check(len(main) <= pos, "insufficient root space")
    buf[: len(main)] = main
    buf[pos : pos + len(table)] = table
    check(
        len(buf) == plan.size and len(marks) == len(names), "unexpected member layout"
    )
    return buf, records, marks


def inspect(plan, placed, native, names, driver):
    hdr = "NX721JFileset26.h"
    check(digest(HERE / hdr) == digest(driver / hdr), "loader source drift")
    buf, records, marks = project(plan, placed, native, names)
    with tempfile.TemporaryDirectory() as d:
        lib = Path(d) / "inspect.dylib"
        subprocess.run(
            [
                "xcrun",
                "clang",
                "-Wall",
                "-Werror",
                "-dynamiclib",
                "-O2",
                "-I",
                driver,
                "-x",
                "c",
                "-",
                "-o",
                lib,
            ],
            check=True,
            text=True,
            input='#include "NX721JFileset26.h"\n'
            "unsigned run(const NxByte *b,NxU64 n){NxCollection v={0};"
            "return NxInspect(b,n,&v)?v.members:0;}\n",
        )
        run = ctypes.CDLL(str(lib)).run
        run.argtypes = [ctypes.c_void_p, ctypes.c_uint64]
        run.restype = ctypes.c_uint
        memory = (ctypes.c_ubyte * len(buf)).from_buffer(buf)
        check(
            run(memory, len(buf)) == len(records),
            "DarwinBoot rejected projected headers",
        )
        for mark in marks:
            for at, fmt, value in [(mark + 56, "<II", (3, 3)), (mark + 40, "<Q", (0,))]:
                old = struct.unpack_from(fmt, buf, at)
                check(old != value, "negative control ineffective")
                put(fmt, buf, at, *value)
                check(
                    run(memory, len(buf)) == 0,
                    "accepted bad offset or overbroad permissions",
                )
                put(fmt, buf, at, *old)
        check(run(memory, len(buf)) == len(records), "header restoration")
    return {
        "members": records,
        "negatives": 2 * len(marks),
        "accepted": True,
        "header_only": True,
        "executable_emitted": False,
        "chains_tested": False,
        "driver_sha256": digest(driver / hdr),
    }
