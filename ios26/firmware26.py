"""Build NX721J UEFI with the 23G90 loader from the K80 source tree."""

import hashlib
import os
import shutil
import subprocess
from pathlib import Path

import sources

HERE = Path(__file__).resolve().parent
DEVICE = HERE.parent
UEFI_PIN = "b01dd4feeed4cd65b1f6bbeb4e980e84d1a7a17b"
CORE_PIN = "39364ec9148c9d761b64ca0d9921b1d45ea25c18"


def require(flag, msg):
    if not flag:
        raise ValueError(msg)


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def call(*args, **kwargs):
    return subprocess.run(list(map(str, args)), check=True, **kwargs)


def revision(path):
    return subprocess.check_output(["git", "-C", path, "rev-parse", "HEAD"], text=True).strip()


def firmware(out, ref, uefi, core):
    require(revision(uefi) == UEFI_PIN and revision(core) == CORE_PIN, "Wrong board/core revisions")
    require(
        not (out.is_relative_to(uefi) or out.is_relative_to(core)), "Keep output outside firmware inputs"
    )
    # The board FD already dispatches DarwinBoot via its FDF. Select the new
    # package at build time, never register a competing loader on FAT.
    require(revision(ref) == sources.K80, "Wrong K80 revision")
    workspace = out / "uefi"
    workspace.mkdir()
    for name in (
        ".git",
        "Common",
        "Conf",
        "Mu_Basecore",
        "Platforms",
        "Resources",
        "Silicium-ACPI",
        "Silicon",
        "scripts",
        "BootShim",
    ):
        src = uefi / name
        require(src.is_dir() and not src.is_symlink(), "Need a prepared UEFI checkout: " + name)
        call("cp", "-cR", src, workspace / name)
    staged = out / "core"
    shutil.copytree(core / "package", staged / "package")
    shutil.copytree(
        ref / "patches/ios26-from-scratch/uefi/darwinboot26/DarwinBootPkg",
        staged / "drivers/DarwinBoot/DarwinBootPkg",
    )
    env = dict(os.environ, UNIXNU_ROOT=str(staged))
    with (out / "firmware.log").open("w") as log:
        call(
            "bash",
            workspace / "scripts/build-nx721j-embedded.sh",
            env=env,
            cwd=workspace,
            stdout=log,
            stderr=subprocess.STDOUT,
        )
    return workspace / "Build/nx721jPkg/DEBUG_CLANGPDB"


def publish(arch, uefi, output):
    import runpy
    import struct

    nx = runpy.run_path(str(uefi / "scripts/nx721j_embedded.py"))
    fd = arch / "FV/SILICIUM_UEFI.fd"
    blob = fd.read_bytes()
    require(len(blob) == 3 * 1024 * 1024, "Unexpected FD size")
    nx["check_fd"](blob)
    volume = nx["fvmain"](blob)
    files = {fd.name: fd}
    for name in ("DarwinBoot", "UniXNU", "Nx721jEmbeddedDxe"):
        efi = arch / "AARCH64" / (name + ".efi")
        raw = efi.read_bytes()
        off = struct.unpack_from("<I", raw, 60)[0]
        require(raw[:2] == b"MZ" and raw[off : off + 6] == b"PE\0\0\x64\xaa", "Expected AArch64 PE")
        embedded = raw in volume
        if name != "UniXNU":
            require(embedded, "Missing from board firmware: " + name)
        print(name, "embedded" if embedded else "standalone")
        files["DarwinBoot26.efi" if name == "DarwinBoot" else efi.name] = efi
    folder = output / "firmware"
    folder.mkdir(exist_ok=True)
    for name, path in files.items():
        target = folder / name
        if not target.exists():
            shutil.copyfile(path, target)
        require(sha(target) == sha(path), "Existing artifact mismatch: " + name)
