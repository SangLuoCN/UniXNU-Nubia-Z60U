"""Repackage a previously verified NX721J disk boot with only a new firmware volume."""

import argparse
import json
import os
import runpy
import shutil
import tempfile
from pathlib import Path

import firmware26 as fw
import package26
from firmware26 import require, sha


def repack(base, new):
    old = base / "Z60U-output/NX721J-iOS26.6.2"
    lab = base / ".local-build/nx26"
    uefi = base / "references/UEFI-Nubia-Z60U"
    k80 = base / "references/UniXNU-zorn"
    require(
        fw.revision(uefi) == fw.UEFI_PIN and fw.revision(k80) == package26.sources.K80,
        "Revision mismatch",
    )
    previous = json.loads((old / "boot/verified.json").read_text())
    installed = json.loads((base / "Z60U-output/NX721J-23G90-deploy/deployment.json").read_text())
    g = json.loads((old / "geometry/device-geometry.json").read_text())
    require(g == json.loads((lab / "bound-root/device-geometry.json").read_text()), "Geometry drift")
    require(
        installed["root_readback_verified_before_and_after_data"]
        and installed["data_initialized"]
        and installed["root_sha256"] == previous["root_sha256"] == g["root_image_sha256"]
        and installed["root_volume_uuid"] == g["root_volume_uuid"] == previous["root_uuid"]
        and sha(old / "boot/boot.img") == previous["boot_sha256"] == installed["boot_sha256"],
        "Deployment mismatch",
    )
    active = new / "boot"
    require(not active.exists(), "Choose a fresh output")
    nx = runpy.run_path(str(uefi / "scripts/nx721j_embedded.py"))
    fd = new / "firmware/SILICIUM_UEFI.fd"
    volume = nx["fvmain"](fd.read_bytes())
    new_driver = (new / "firmware/Nx721jEmbeddedDxe.efi").read_bytes()
    require(
        new_driver in volume
        and new_driver != (old / "firmware/Nx721jEmbeddedDxe.efi").read_bytes()
        and b"NX721J-HIRAM-v1" in new_driver,
        "Missing high RAM driver",
    )
    with tempfile.TemporaryDirectory(dir=new) as td:
        temp = Path(td)
        dest = temp / "boot"
        dest.mkdir()
        for name in ["kernel.macho.adt", "kernel.macho.trustcache", "payload.img"]:
            shutil.copyfile(old / "boot" / name, dest / name)
        require(sha(dest / "payload.img") == previous["fat_sha256"], "Existing FAT changed")
        cd = package26.get_hashes(lab, old, temp)
        nx["package"](fd, dest / "payload.img", None, None, dest / "boot.img")
        info = package26.check_boot(k80, lab, uefi, old, dest, g, cd, temp, firmware=new / "firmware")
        for key in (
            "kernel",
            "components",
            "args",
            "trust",
            "fat_members",
            "fat_sha256",
            "fat_crc32",
            "root_sha256",
            "root_uuid",
            "shim_sha256",
        ):
            require(info[key] == previous[key], "Unexpected change: " + key)
        require(
            info["boot_sha256"] != previous["boot_sha256"] and info["fd_sha256"] == sha(fd),
            "Missing update",
        )
        info.update(
            previous_boot_sha256=previous["boot_sha256"],
            root_installed_on_device="previously verified, not re-read",
            recovery_prearmed_on_device="recheck required after entering Recovery",
            high_ram_driver_sha256=sha(new / "firmware/Nx721jEmbeddedDxe.efi"),
        )
        (dest / "verified.json").write_text(json.dumps(info, indent=2) + "\n")
        dest.rename(active)
        print("PASS unchanged FAT, ADT, trust bundle, kernel, root identity, boot args and shim")
        print("Repacked", info["boot_sha256"], info["boot_bytes"])


if __name__ == "__main__":
    os.umask(0o077)
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("output", type=Path)
    p.add_argument("--workspace", type=Path, default=Path(__file__).resolve().parents[3])
    opts = p.parse_args()
    repack(opts.workspace.resolve(), opts.output.resolve())
