"""Host-only component builds in the prepared 23G90 workspace."""

import json
import os
import runpy
import subprocess
import sys
from pathlib import Path

import sources
from firmware26 import CORE_PIN, call, require, revision, sha


def rebuild(stage, lab, cache):
    ref = lab / "UniXNU-zorn"
    core = lab / "UniXNU"
    require(revision(ref) == sources.K80 and revision(core) == CORE_PIN, "Source identity")
    call("git", "-C", ref, "diff", "--quiet", "HEAD", "--")
    dest = lab / "kernel"
    k = runpy.run_path(str(ref / "scripts/build-zorn-ios26-kernel.py"))
    if stage == "iris":
        call(sys.executable, ref / "drivers/QcomIris/tools/fetch-sources.py", "--offline")
        pins = json.loads(k["UPSTREAMS_FILE"].read_text())["upstreams"]
        up = sources.fetch(cache, pins)
        c, cpp = k["write_synthetic_recipes"](up, dest, k["detect_sdk"](None))
        import target_assets26

        target_assets26.iris(ref, lab, k, dest, c, cpp)
    elif stage == "metal":
        pins = json.loads((core / "scripts/data/adreno-compiler-inputs.json").read_text())["mesa"]
        require(revision(lab / "mesa/src") == pins["commit"], "Mesa source revision")
        nm = lab / "NativeMetal"
        require(revision(nm) == "bb5a94e9436866d5ed7327c5229421c84f547f07", "NativeMetal pin")
        env = dict(
            os.environ,
            RUSTUP_HOME=str(lab / "rustup"),
            CARGO_HOME=str(lab / "cargo"),
            UNIXNU_WORKSPACE=str(lab),
            UNIXNU_UPSTREAM=str(core),
            UNIXNU_NATIVE_METAL_DRV=str(nm),
            ZORN_MESA_ROOT=str(lab / "mesa"),
            ZORN_METAL_OUT=str(dest / "native-metal-r3"),
            ZORN_METAL_SCOPED_V1="1",
            ZORN_METAL_GMEM5_FB="1",
            ZORN_METAL_TILE64K="1",
            ZORN_METAL_CA_TRIPLE="1",
            ZORN_METAL_CA_FREE_WAKEUP="1",
        )
        rustc = subprocess.check_output(
            ["rustup", "which", "--toolchain", "nightly-2026-11-03", "rustc"], env=env, text=True
        ).strip()
        env["ZORN_RUST_BIN"] = str(Path(rustc).parent)
        call(sys.executable, ref / "scripts/build-zorn-native-metal-r3.py", env=env)


def collect(lab, out):
    """Keep nonbootable reference results distinct from NX721J firmware."""
    import re
    import shutil

    require(not (out / "linked").exists() and not (out / "boot").exists(),
            "Complete build present. Use host26.py audit-release to refresh status.")
    kernel = lab / "kernel"
    dest = out / "reference-only"
    dest.mkdir(exist_ok=True)
    for rel in [
        "native-metal-r3/NativeAdrenoMetal.bundle",
        "audio-hal/ZornAudio.driver",
        "poster-init/libzornposter26.dylib",
        "ath12k-wifi-objs/wpa_supplicant",
    ]:
        src = kernel / rel
        call("codesign", "--verify", "--strict", src)
        target = dest / src.name
        if not target.exists():
            if src.is_dir():
                shutil.copytree(src, target)
            else:
                shutil.copy2(src, target)
        for p in src.rglob("*") if src.is_dir() else [src]:
            if p.is_file():
                require(
                    sha(p) == sha(target / p.relative_to(src) if src.is_dir() else target),
                    "Stale reference output: " + p.name,
                )
        call("codesign", "--verify", "--strict", target)
    checks = out / "checks"
    checks.mkdir(exist_ok=True)
    for log in [
        "verify.log",
        "apple-archive-check.log",
        "test-current.log",
        "verified-root-tests.log",
        "policy-regression.log",
        "production-link.log",
        "root-current.log",
        "oem/extract.log",
        "oem/ipsw-inputs.log",
        "oem/board-inputs.json",
        "oem/iris.log",
        "oem/board.log",
        "oem-objects.json",
        "firmware/origin.json",
        "kernel-abi.json",
        "wifi-inputs.json",
        "wifi-full.log",
        "audit-link.log",
        "linux-firmware/verification.json",
        "kernel/reference-compile.json",
        "kernel/logs/board/1323-ZornGen7FirmwareAssets26.cpo.log",
        "kernel/logs/iris/build-qcom-iris.log",
    ]:
        path = lab / log
        if path.exists():
            (checks / path.name).write_text(
                path.read_text(errors="replace").replace(str(lab.parent.parent), "$WORK")
            )
    errors = (lab / "audit-link.log").read_text()
    unresolved = re.findall(r'^  "([^"]+)", referenced from:', errors, re.MULTILINE)
    attempted = int(re.search(r"linking (\d+) from-scratch objects", (lab / "link.log").read_text())[1])
    groups = [
        "board-objs",
        "storage-objs",
        "qcom-iris-objs",
        "verified-libraries",
        "zorn-audio-objs",
        "ath12k-wifi-objs",
    ]
    counts = {name: sum(p.suffix in (".o", ".cpo") for p in (kernel / name).iterdir()) for name in groups}
    missing_groups = {"root": [], "gpu": [], "iris": [], "other": []}
    for symbol in unresolved:
        if "ZornGen7" in symbol:
            category = "gpu"
        elif symbol.startswith("_zorn_iris_fw_"):
            category = "iris"
        elif "Root" in symbol or "ZornHfsImage26" in symbol:
            category = "root"
        else:
            category = "other"
        missing_groups[category].append(symbol)
    units = json.loads((kernel / "nx-board-compile.json").read_text())["units"]
    missing = [u["output"] for u in units if not (kernel / "board-objs" / u["output"]).is_file()]
    total = len(
        json.loads((lab / "UniXNU-zorn/patches/ios26-from-scratch/board-manifest.json").read_text())[
            "units"
        ]
    )
    # These files stay local alongside the other user-supplied build inputs.
    import oem26

    pack = lab / "firmware"
    oem26.check_pack(pack)
    folder = out / "NX721J-OEM"
    folder.mkdir(exist_ok=True)
    for name in oem26.PROFILE["files"]:
        dst = folder / name
        dst.parent.mkdir(exist_ok=True)
        if not dst.exists():
            shutil.copyfile(pack / name, dst)
        require(sha(dst) == sha(pack / name), "Firmware copy mismatch: " + name)
    shutil.copyfile(pack / "origin.json", folder / "origin.json")
    oem26.check_pack(folder)
    record = {
        "target": "NX721J",
        "os": sources.PROFILE,
        "k80": sources.K80,
        "core": CORE_PIN,
        "observed_link_inputs": attempted,
        "unresolved_count": len(unresolved),
        "unresolved": unresolved,
        "unresolved_by_dependency": {k: len(v) for k, v in missing_groups.items()},
        "upstream_board_units": total,
        "selected_board_units": len(units),
        "missing_board_objects": missing,
        "goodix_bus_connected": False,
        "firmware_provenance": "NX721J-OEM/origin.json",
        "firmware_bundle_verified": True,
        "hardware_pas_verified": False,
        "scm_version_confirmed": False,
        "linker_warnings": sorted(
            set(re.findall(r"ld: warning: (.*)", errors.replace(str(lab.parent.parent), "$WORK")))
        ),
        "intermediate_objects": counts,
        "linked_kernel": False,
        "root_bound": json.loads((kernel / "nx-geometry.json").read_text())["root_bound"],
        "bootable": False,
        "device_tested": False,
    }
    (checks / "status.json").write_text(json.dumps(record, indent=2) + "\n")
    print(attempted, len(unresolved), counts)
