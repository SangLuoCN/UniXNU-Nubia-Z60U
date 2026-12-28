"""Negative tests for the actual host-only binding path."""

import hashlib
import json
import subprocess

from firmware26 import require
from root26 import verify_read_table
from wireless26 import check


def readback(tmp):
    root = tmp / "test-volume"
    table = tmp / "test-table"
    raw = bytes(range(256)) * 256 + bytes([0x5A]) * 65536
    root.write_bytes(raw)
    digest = hashlib.sha256(raw).hexdigest()
    records = b"".join(hashlib.sha256(raw[i : i + 65536]).digest() for i in (0, 65536))
    table.write_bytes(records)
    verify_read_table(root, table, digest)
    for blob in (records[:32], records + b"X", records[::-1], records[32:] + records[:32]):
        table.write_bytes(blob)
        try:
            verify_read_table(root, table, digest)
        except ValueError:
            continue
        raise ValueError("Accepted invalid table")
    table.write_bytes(records)
    root.write_bytes(raw[:-1] + b"Y")
    try:
        verify_read_table(root, table, digest)
    except ValueError:
        print("PASS complete 64 KiB groups, reordered/truncated entries and modified volume rejected")
        return
    raise ValueError("Accepted changed volume")


def check_objects(lab):
    folder = lab / "kernel/board-objs"

    def nm(name, option="-u"):
        (path,) = folder.glob(name)
        return subprocess.check_output(["xcrun", "nm", option, str(path)], text=True)

    (trial,) = folder.glob("*PlatformTrial26.o")
    raw = trial.read_bytes()
    require(
        all(
            x in raw
            for x in [b"zte,nx721j\0", b"psci-method\0", b"zorn_wdt\0", b"zorn26_prearmed_recovery\0"]
        )
        and b"xiaomi,zorn\0" not in raw,
        "Invalid platform object",
    )
    owner = nm("*UfsOwner26.cpo")
    require(
        "_zorn26_platform_recovery_ready" in owner and "_PE_state" in owner,
        "Missing video/recovery checks",
    )
    require("_zornVerifyRootReadPolicy26" in nm("*HfsRoot26.cpo"), "Root policy call missing")
    require("_geni_spi_transfer" in nm("*NX721JTouch26.cpo"), "Missing GENI transport")
    header = lab / "kernel/nx-headers/ZornRootWindow26.h"
    if not json.loads((lab / "kernel/nx-geometry.json").read_text())["root_bound"]:
        require(
            "ImageSha256" in nm("*RootPlatform26.cpo")
            and "extern const uint8_t ImageSha256" in header.read_text(),
            "Root identity unexpectedly bound",
        )
    print("PASS ARM64e consumers, genuine recovery and root verification calls, GENI transport")
    check(lab)


def shim_size(uefi):
    import runpy

    # Compile just the header/shim contract; never persist an image built
    # with this test CRC. The packaging stage requires the actual FAT CRC.
    nx = runpy.run_path(str(uefi / "scripts/nx721j_embedded.py"))
    size = 192 << 20
    require(nx["MAX_FAT"] >= size, "NX721J embedded payload reservation")
    shim = nx["compile_shim"](size, 0xC10C23)
    nx["check_shim"](shim, size, 0xC10C23)
    for n, crc in [(size - 512, 0xC10C23), (size, 0xC10C24)]:
        try:
            nx["check_shim"](shim, n, crc)
        except ValueError:
            continue
        raise ValueError("Shim accepted damaged metadata")
    try:
        nx["compile_shim"](nx["MAX_FAT"] + 512, 0)
    except ValueError:
        print("PASS NX721J BootShim 192 MiB size, bad length/CRC and oversized payload rejection")
        return
    raise ValueError("BootShim accepted oversized payload")
