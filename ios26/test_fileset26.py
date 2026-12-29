"""Produce a parser fixture in memory from the local native kernel. Nothing here builds a boot image."""

import collections
import shutil
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

import fileset26
import security26 as sc

HERE = Path(__file__).resolve().parent
BASE = HERE.parents[2]
LAB = BASE / ".local-build/nx26"
sys.path.insert(0, str(LAB / "UniXNU/kits/XnuPrelink"))
PAGE = 16384


def mem_fixture(raw, extra=0):
    from fileset_emit import chain_word
    from kc_image import Image

    image = Image(raw)
    hdr = image.base - PAGE
    out = bytearray(max(s["va"] + s["size"] - hdr for s in image.segments))
    pack = struct.pack

    def seg(name, addr, size, prot):
        return pack(
            "<II16s4Q4I", 0x19, 72, name, addr, size, addr - hdr, size, prot, prot, 0, 0
        )

    roots = [seg(b"__TEXT", hdr, PAGE, 1)]
    nested = []
    live = [s for s in image.segments if s["size"]]
    for s in live:
        at = s["va"] - hdr
        pos = s["command_offset"]
        prot = struct.unpack_from("<I", raw, pos + 60)[0]
        roots.append(seg(("NX" + s["name"]).encode(), s["va"], s["size"], prot))
        out[at : at + s["filesize"]] = raw[s["fileoff"] : s["fileoff"] + s["filesize"]]
        size = struct.unpack_from("<I", raw, pos + 4)[0]
        m = bytearray(raw[pos : pos + size])
        struct.pack_into("<Q", m, 40, at)
        for off in range(72, size, 80):
            old = struct.unpack_from("<I", m, off + 48)[0]
            if old:
                struct.pack_into("<I", m, off + 48, at + old - s["fileoff"])
        nested.append(m)
    entry, length = image.command(5)
    thread = raw[entry : entry + length]
    nested.append(thread)

    def header(kind, cmds):
        return pack(
            "<8I",
            0xFEEDFACF,
            0x100000C,
            0xC0000002,
            kind,
            len(cmds),
            sum(map(len, cmds)),
            0,
            0,
        ) + b"".join(cmds)

    h = header(2, nested)
    assert len(h) < PAGE
    out[PAGE : PAGE + len(h)] = h
    groups = collections.defaultdict(lambda: collections.defaultdict(list))
    for site, ptr in sorted(image.fixups().items()):
        (i,) = [
            i
            for i, s in enumerate(live, 1)
            if s["va"] <= site and site + 8 <= s["va"] + s["filesize"]
        ]
        groups[i][(site - live[i - 1]["va"]) // PAGE].append((site, ptr))
    # Unexecutable Mach-O header fixtures exercise extension indexing and
    # duplicate detection. Do not use any stock extension or registered name.
    more = []
    for i in range(extra):
        off = len(out)
        member = seg(b"__TEXT", hdr + off, PAGE, 1)
        out += header(11, [member]).ljust(PAGE, b"\0")
        roots.append(seg(f"__MOCK{i}".encode(), hdr + off, PAGE, 1))
        label = f"local.test.member.{i}".encode()
        more.append(pack("<IIQQII24s", 0x80000035, 56, hdr + off, off, 32, 0, label))
    table = bytearray(4 + 4 * (len(roots) + 1))
    struct.pack_into("<I", table, 0, len(roots) + 1)
    for i, pages in groups.items():
        start = len(table)
        struct.pack_into("<I", table, 4 + 4 * i, start)
        count = max(pages) + 1
        table += (
            pack("<IHHQIH", 22 + 2 * count, PAGE, 8, live[i - 1]["va"] - hdr, 0, count)
            + b"\xff\xff" * count
        )
        for page, items in pages.items():
            struct.pack_into("<H", table, start + 22 + 2 * page, items[0][0] % PAGE)
            for j, (site, ptr) in enumerate(items):
                step = (items[j + 1][0] - site) // 4 if j + 1 < len(items) else 0
                struct.pack_into(
                    "<Q", out, site - hdr, chain_word(*ptr[1:], ptr[0] - hdr, step)
                )
    data = pack("<7I", 0, 28, 28 + len(table), 28 + len(table), 0, 1, 0) + table
    size = (len(data) + PAGE - 1) // PAGE * PAGE
    roots.extend(
        [
            seg(b"__LINKEDIT", hdr + len(out), size, 1),
            thread,
            pack("<4I", 0x80000034, 16, len(out), len(data)),
            pack(
                "<IIQQII24s",
                0x80000035,
                56,
                image.base,
                PAGE,
                32,
                0,
                b"com.apple.kernel",
            ),
        ]
    )
    roots.extend(more)
    out += data.ljust(size, b"\0")
    h = header(12, roots)
    assert len(h) < PAGE
    out[: len(h)] = h
    return out


def test(second=None):
    source = LAB / "r9b/final"
    kernel = source / "progress/linked/kernel.macho"
    raw = kernel.read_bytes()
    if sc.sha(raw) != sc.KERNEL:
        raise ValueError("wrong fixture image")
    with tempfile.TemporaryDirectory() as td:
        dest = Path(td) / "driver"
        shutil.copytree(source / "core/drivers/DarwinBoot/DarwinBootPkg/Driver", dest)
        fileset26.stage(dest)
        exe = Path(td) / "test"
        subprocess.run(
            [
                "xcrun",
                "--sdk",
                "macosx",
                "clang",
                "-Wall",
                "-Werror",
                "-O2",
                "-fsanitize=address,undefined",
                "-I",
                dest,
                HERE / "test_fileset26.c",
                "-o",
                exe,
            ],
            check=True,
        )
        from kc_image import Image

        images = [(kernel, 0)]
        if second is not None:
            images.append((second, 11))
        for path, extra in images:
            material = path.read_bytes()
            if extra:
                import json

                receipt = json.loads((path.parent / "build-manifest.json").read_text())
                if sc.sha(material) != receipt["kernel_sha256"]:
                    raise ValueError("native input changed")
            pointers = Image(material).fixups()
            auth = sum(bool(v[1]) for v in pointers.values())
            blob = mem_fixture(material, extra)
            subprocess.run(
                [
                    exe,
                    path,
                    str(len(blob)),
                    str(auth),
                    str(len(pointers) - auth),
                    str(1 + extra),
                ],
                input=blob,
                check=True,
            )
            del blob, material, pointers


if __name__ == "__main__":
    test()
