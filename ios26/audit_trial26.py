"""Offline verification of a private R3 image against its deployed root and V3 format."""

import argparse
import hashlib
import json
import os
import runpy
import struct
import tempfile
import tomllib
import zlib
from pathlib import Path

import package26
import tree26
from firmware26 import require, sha
from trial26 import (
    firmware_check,
    read,
    validate_menu,
    validate_tree,
    verified_properties,
)


def audit(base, ws, dest):
    target = dest / "boot/boot.img"
    require(
        target.is_file()
        and not target.is_symlink()
        and target.stat().st_nlink == 1
        and not target.stat().st_mode & 0o077,
        "Private single-use boot file required",
    )
    require(
        not any(p.suffix in [".adt", ".bin"] or p.name == "payload.img" for p in dest.rglob("*")),
        "Private raw material left in output",
    )
    lab = base / ".local-build/nx26"
    ref = base / "references/UniXNU-zorn"
    fw = base / "references/UEFI-Nubia-Z60U"
    archive = base / "Z60U-output"
    original = archive / "NX721J-iOS26.6.2"
    old = archive / "NX721J-23G90-R2"
    current = read(dest / "boot/verified.json")
    previous = read(old / "boot/verified.json")
    deploy = read(archive / "NX721J-23G90-deploy/deployment.json")
    nx = runpy.run_path(str(fw / "scripts/nx721j_embedded.py"))
    image = target.read_bytes()
    require(
        sha(target) == current["boot_sha256"] != previous["boot_sha256"]
        and current["private_single_use"],
        "Wrong image",
    )
    check = runpy.run_path(str(base / ".local-build/nx-lan/v3/nximage.py"))["check"]
    result = check(target, current["boot_sha256"])
    layers = nx["inspect"](image)
    require(
        layers["image_sha256"] == result["sha256"] and layers["fat_crc32"] == result["fat_crc32"],
        "Bridge metadata mismatch",
    )
    raw = zlib.decompress(image[4096 : 4096 + struct.unpack_from("<I", image, 8)[0]], 31)
    require(raw[4096:0x301000] == (dest / "firmware/SILICIUM_UEFI.fd").read_bytes(), "Different FD")
    arch = ws / "uefi/Build/nx721jPkg/DEBUG_CLANGPDB"
    verify = firmware_check(arch, ws, ref, base / "references/uefi-zorn", nx, dest / "firmware")
    require(verify == read(dest / "checks/firmware.json"), "Firmware receipt")
    with tempfile.TemporaryDirectory(dir=lab) as scratch:
        fat = Path(scratch) / "readback.img"
        fat.write_bytes(raw[0x301000:])
        require(sha(fat) == current["fat_sha256"] == layers["fat_sha256"], "FAT mismatch")
        primary = raw[0x301000:0x301200]
        start = 0x301000 + 512 * struct.unpack_from("<H", primary, 50)[0]
        backup = raw[start : start + 512]
        require(backup == primary, "FAT copies differ")
        menu = tomllib.loads(nx["read_payload_file"](fat, "unixnu.toml").decode("ascii"))
        validate_menu(menu, primary, backup)
        require(
            "driver" not in menu and not menu["kits"]["autoload"] and "initrd" not in menu["entry"][0],
            "Unexpected driver or initrd",
        )
        files = {
            name: nx["read_payload_file"](fat, "Payloads/" + name) for name in current["fat_members"]
        }
        require(
            all(
                hashlib.sha256(blob).hexdigest() == current["fat_members"][name]
                for name, blob in files.items()
            ),
            "Files differ",
        )
        require(
            files["kernel.macho"] == (original / "linked/kernel.macho").read_bytes()
            and files["kernel.macho.trustcache"] == (old / "boot/kernel.macho.trustcache").read_bytes(),
            "Kernel or trust cache changed",
        )
        adt = files["kernel.macho.adt"]
        prior = (old / "boot/kernel.macho.adt").read_bytes()
        validate_tree(
            ref,
            adt,
            prior,
            current["fat_members"]["kernel.macho.adt"],
            verified_properties(ref, lab, prior),
        )
        nodes = tree26.verify(ref, adt, (lab / "kernel/nx-headers/ZornRootWindow26.h").read_text())
        ch = nodes["/chosen"]
        require(
            deploy["root_sha256"] == current["root_sha256"] == ch["zorn26,root-image-sha256"].hex()
            and deploy["root_volume_uuid"] == current["root_uuid"]
            and ch["darwinboot-memory-size"] == struct.pack("<Q", 8 << 30),
            "Bound root or DRAM mismatch",
        )
        require(
            current["args"] == previous["args"] == package26.ARGS
            and current["trust"] == previous["trust"]
            and current["components"] == previous["components"],
            "Boot contract changed",
        )
        material = ch["houji,pac-entropy"]
        require(
            raw.count(material) == 1
            and all(
                material not in f.read_bytes() for f in dest.rglob("*") if f.is_file() and f != target
            ),
            "Unexpected copy of private trial material",
        )
    result.update(
        firmware_only_checked_on_host=True,
        os_boot_confirmed=False,
        boot_request_sent=False,
        kernel_and_trust_equal_r2=True,
        verified_root_equal_deployment=True,
        full_boot_args_preserved=True,
        return_timeout=menu["boot"]["return_timeout"],
        independent_v3_readback=True,
    )
    return result


if __name__ == "__main__":
    os.umask(0o077)
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("--workspace", type=Path, default=Path(__file__).resolve().parents[3])
    a.add_argument("--firmware-work", type=Path, required=True)
    a.add_argument("--output", type=Path, required=True)
    opts = a.parse_args()
    print(
        json.dumps(
            audit(opts.workspace.resolve(), opts.firmware_work.resolve(), opts.output.resolve()), indent=2
        )
    )
