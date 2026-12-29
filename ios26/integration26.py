"""Host checks for R10. This stage never invokes a packager or connects to a phone."""

import json
import runpy
import shutil
import tempfile
from pathlib import Path

import abi26
import early_security26
import firmware26
import k80_cache26
import trial26
from native_trust26 import check, digest


def verify_driver(base, work):
    uefi = base / "references/UEFI-Nubia-Z60U"
    ref = base / "references/UniXNU-zorn"
    zorn = base / "references/uefi-zorn"
    data = work / "fw"
    arch = data / "uefi/Build/nx721jPkg/DEBUG_CLANGPDB"
    if not data.exists():
        data.mkdir(mode=0o700)
        arch = firmware26.firmware(
            data,
            ref,
            uefi,
            base / ".local-build/nx26/UniXNU",
            trial_uefi=zorn,
            trial_revision="R10-host",
        )
    with tempfile.TemporaryDirectory(dir=work) as tmp:
        tmp = Path(tmp)
        firmware26.publish(arch, uefi, tmp)
        folder = tmp / "firmware"
        for name in ("RngDxe.efi", "ResetSystemRuntimeDxe.efi"):
            shutil.copyfile(arch / "AARCH64" / name, folder / name)
        tool = runpy.run_path(str(uefi / "scripts/nx721j_embedded.py"))
        result = trial26.firmware_check(
            arch, data, ref, zorn, tool, folder, fileset=True
        )
        result.update(
            firmware_sha256=digest(folder / "SILICIUM_UEFI.fd"),
            fileset_test_profile=True,
            physical_boot_confirmed=False,
        )
        return result


def run(base):
    work = base / ".local-build/nx26/r10/integration"
    out = base / "Z60U-output/NX721J-23G90-R10-integration"
    work.mkdir(parents=True, exist_ok=True, mode=0o700)
    out.mkdir(parents=True, exist_ok=True, mode=0o700)

    def save(name, data):
        (out / name).write_text(json.dumps(data, indent=2) + "\n")

    proof = k80_cache26.verify(base, work)
    save("k80-control.json", proof)
    save("firmware.json", verify_driver(base, work))
    native = work / "native-link"
    if not native.exists():
        early_security26.host_link(base, native)
    with tempfile.TemporaryDirectory(dir=work) as tmp:
        fresh = early_security26.build(base, Path(tmp))
        check(
            fresh == json.loads((native / "native-objects.json").read_bytes()),
            "rebuild isolated link after changing inputs",
        )
        save("early.json", fresh)
    abi26.audit(base, work, out)
    evidence = abi26.integrated(base, work, out)
    save("status.json", status(evidence))


def status(evidence):
    remain = {
        k: entry["unmatched"]
        for k, entry in evidence["after_verified_blocks"].items()
        if entry["unmatched"]
    }
    reasons = [
        "original_security_components_not_merged",
        "real_initializers_not_qualified",
    ]
    if remain:
        reasons.insert(0, "unresolved_native_references")
    return {
        "unresolved_by_component": remain,
        "blocking_conditions": reasons,
        "bootable": False,
        "boot_image_generated": False,
        "device_access": False,
    }
