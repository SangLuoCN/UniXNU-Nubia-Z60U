"""Strict staging for a real NX721J kernel. No payload fabrication or device I/O."""

import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

import ci_report
import root26
import sources
import tree26
from firmware26 import call, require, sha
from geometry26 import geometry

BUNDLES = {
    "wpa_supplicant": ("ath12k-wifi-objs/wpa_supplicant", "ath12k-wifi-objs/wpa-trust.json"),
    "poster_init": ("poster-init/libzornposter26.dylib", "poster-init/trust.json"),
    "native_metal": ("native-metal-r3/NativeAdrenoMetal.bundle", "native-metal-r3/trust.json"),
    "zorn_audio": ("audio-hal/ZornAudio.driver", "audio-hal/trust.json"),
}


def retain_receipts(kernel, dest):
    """Keep the metadata the upstream linker needs when run in an isolated directory."""
    result = {}
    for name, (rel, receipt) in BUNDLES.items():
        obj = kernel / rel
        call("codesign", "--verify", "--strict", obj)
        info = subprocess.check_output(
            ["codesign", "--display", "--verbose=4", obj], stderr=subprocess.STDOUT, text=True
        )
        (current,) = re.findall(r"^CDHash=([a-f0-9]{40})$", info, re.MULTILINE)
        require(
            json.loads((kernel / receipt).read_text())["cdhash"] == current,
            "Stale component receipt: " + name,
        )
        result[name] = current
        target = dest / receipt
        target.parent.mkdir(exist_ok=True)
        shutil.copyfile(kernel / receipt, target)
    return result


def current_inputs(ref, lab, out, snapshots):
    root = out / "root/ios26-root.hfsx"
    kernel = lab / "kernel"
    require(root.is_file(), "Missing 23G90 HFSX root. No kernel can be released.")
    g = geometry(ref, snapshots, root)
    require(
        g == json.loads((kernel / "nx-geometry.json").read_text()),
        "Rebuild board against the current root",
    )
    require(root26.bound_data(lab, g) is not None, "Verified owner policy absent")
    require(
        sha(out / "pid1/init")
        == json.loads((root.parent / "root-manifest.json").read_text())["pid1_sha256"],
        "PID 1 changed after root composition",
    )
    tree26.verify(
        ref,
        (lab / "bound-root/kernel.macho.adt").read_bytes(),
        (kernel / "nx-headers/ZornRootWindow26.h").read_text(),
    )
    for name in ["ZornVerifiedRootSignedPolicy26.h", "ZornVerifiedRootTable26.h"]:
        require(
            sha(kernel / "nx-headers" / name) == sha(lab / "bound-root/verified" / name),
            "Board objects predate policy binding",
        )
    board = kernel / "board-objs"
    expected = {u["output"] for u in json.loads((kernel / "nx-board-compile.json").read_text())["units"]}
    actual = {p.name for p in board.iterdir() if p.suffix in (".o", ".cpo")}
    require(
        expected == actual and all((board / f).stat().st_size for f in expected), "Incomplete board build"
    )
    import target_assets26

    target_assets26.verify_objects(ref, lab)
    fw = target_assets26.select(ref, lab)
    iris = fw / "iris" / target_assets26.IRIS
    require(
        iris.read_bytes() in (kernel / "qcom-iris-objs/zorn_iris_fw.o").read_bytes(),
        "Iris input mismatch",
    )
    return g


def publish(dest, out, geom, receipts):
    """Publish only after the unmodified reference linker has reported success."""
    directory = dest / "kernel"
    kernel = directory / "kernel.macho"
    meta = json.loads((directory / "build-manifest.json").read_text())
    check = ci_report.inspect(kernel.read_bytes())
    require(
        meta["profile"] == sources.PROFILE
        and meta["kernel_sha256"] == check["sha256"]
        and meta["kernel_bytes"] == check["size"]
        and meta["undefined_symbols"] == check["undefined"] == 0
        and check["pac_config"]
        and check["pac_keys_section"],
        "Invalid kernel metadata",
    )
    require(check["base"] == "0xfffffff006000000", "Unexpected DarwinBoot26 virtual base")
    require(meta["trust_cdhashes"] == receipts, "Code identity mismatch at link")
    target = out / "linked"
    require(not target.exists(), "Linked directory already exists")
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        ready = Path(tmp) / "linked"
        ready.mkdir()
        shutil.copyfile(kernel, ready / "kernel.macho")
        require(sha(ready / "kernel.macho") == check["sha256"], "Kernel copy failed")
        meta.update(
            kernel=str(target / "kernel.macho"),
            target="NX721J",
            root_sha256=geom["root_image_sha256"],
            root_uuid=geom["root_volume_uuid"],
            bootable=False,
            device_tested=False,
        )
        (ready / "build-manifest.json").write_text(json.dumps(meta, indent=2) + "\n")
        ready.rename(target)


def configure_linker(stage):
    """Keep the native section alignment and make the final segment order explicit."""
    original = stage.__globals__["run"]
    bss = "-Wl,-sectalign,__DATA,__bss,0x1000"
    order = "-Wl,-segment_order,"
    trailer = [
        "__PRELINK_TEXT",
        "__PRELINK_INFO",
        "__PLK_TEXT_EXEC",
        "__PRELINK_DATA",
        "__PLK_DATA_CONST",
        "__PLK_LLVM_COV",
        "__PLK_LINKEDIT",
        "__LINKINFO",
    ]

    def run(cmd, **kwargs):
        if "-Wl,-kernel" in cmd:
            cmd = list(cmd)
            require(cmd.count(bss) == 1, "Unexpected BSS setting")
            cmd[cmd.index(bss)] = "-Wl,-sectalign,__DATA,__bss,0x4000"
            (i,) = [n for n, c in enumerate(cmd) if c.startswith(order)]
            old = cmd[i][len(order) :].split(":")
            require(
                old.count("__LINKEDIT") == 1 and set(trailer).isdisjoint(old),
                "Check reference link order",
            )
            # __PRELINK_TEXT is an explicitly fixed, empty, low VA placeholder.
            # No live segment should inherit its low address via -segment_order.
            trailer_order = trailer[1:] + [trailer[0]]
            old.remove("__LINKEDIT")  # ld places it last automatically
            cmd[i] = order + ":".join(old + trailer_order)
            print(
                "NX721J linker layout",
                cmd[i],
                cmd[cmd.index("-Wl,-sectalign,__DATA,__bss,0x4000")],
                flush=True,
            )
            log = kwargs["log"]
            (log.parent / "effective-link.json").write_text(json.dumps(cmd, indent=2) + "\n")
        return original(cmd, **kwargs)

    stage.__globals__["run"] = run
