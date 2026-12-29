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


def stage_high_ram(workspace):
    """Patch the disposable Stage 1 copy only, keeping the board repository pinned."""
    directory = workspace / "Platforms/ZTE/nx721jPkg/Drivers/Nx721jBootMemoryDxe"
    driver = directory / "Nx721jEmbeddedDxe.c"
    inf = driver.with_suffix(".inf")
    changes = [
        (inf, "  Nx721jEmbeddedDxe.c", "  Nx721jEmbeddedDxe.c\n  NxHighRam26.c"),
        (
            inf,
            "  SiliciumPkg/SiliciumPkg.dec",
            "  SiliciumPkg/SiliciumPkg.dec\n  UefiCpuPkg/UefiCpuPkg.dec",
        ),
        (
            inf,
            "[LibraryClasses]",
            "[LibraryClasses]\n  ArmMmuLib\n  DxeServicesTableLib\n  FdtLib\n  HobLib",
        ),
        (inf, "[Protocols]", "[Guids]\n  gSiliciumEntryArgHobGuid  ## CONSUMES\n\n[Protocols]"),
        (
            driver,
            '#include "Nx721jRamdisk.h"',
            """#include "Nx721jRamdisk.h"

EFI_STATUS NxRegisterHighRam (UINT64 FatAddress, UINT64 FatSize, UINTN *Stage);""",
        ),
        (driver, "HorizontalResolution < 512", "HorizontalResolution < 728"),
        (
            driver,
            "  Status = Nx721jInstallDisk",
            """  Status = NxRegisterHighRam (Box.Address, Box.Size, &Stage);
  if (EFI_ERROR (Status)) {
    Report (Stage, Status);
    return Status;
  }
  Status = Nx721jInstallDisk""",
        ),
    ]
    for path, old, new in changes:
        text = path.read_text()
        require(text.count(old) == 1, "Unexpected Stage 1 source: " + old)
        path.write_text(text.replace(old, new))
    shutil.copyfile(HERE / "NxHighRam26.c", directory / "NxHighRam26.c")


def firmware(out, ref, uefi, core, *, trial_uefi=None, trial_revision="R3"):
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
    stage_high_ram(workspace)
    staged = out / "core"
    shutil.copytree(core / "package", staged / "package")
    shutil.copytree(
        ref / "patches/ios26-from-scratch/uefi/darwinboot26/DarwinBootPkg",
        staged / "drivers/DarwinBoot/DarwinBootPkg",
    )
    if trial_uefi is not None:
        import trial_firmware26

        trial_firmware26.stage(workspace, staged, core, ref, trial_uefi, trial_revision)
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
