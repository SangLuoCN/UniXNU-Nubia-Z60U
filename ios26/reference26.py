"""Repeat the R9B comparison using the isolated symbol-bearing 16 KiB RELEASE/LTO build."""

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import security26 as sc
from native_trust26 import check

REFERENCE = "292b44bd8aa9b5f96921791dc3afacad1625118985b33083e78120421e78847a"


def compare(base):
    lab = base / ".local-build/nx26"
    directory = lab / "r10/reference-lto/kernel"
    report = base / "Z60U-output/NX721J-23G90-R10-host"
    control = json.loads((report / "prelink.json").read_bytes())
    check(
        control["native_sha256"] == sc.KERNEL
        and control["decompressed_sha256"] == sc.KC,
        "run native-preflight with the same inputs first",
    )
    file = directory / "reference-16k.macho"
    rec = json.loads((directory / "reference-16k-manifest.json").read_bytes())
    ref = file.read_bytes()
    check(
        rec["reference_only"]
        and not rec["bootable"]
        and rec["undefined_symbols"] == 0
        and rec["kernel_sha256"] == sc.sha(ref) == REFERENCE
        and rec["lto_units"] == 1119
        and rec["profile"] == sc.sources.PROFILE
        and b"RELEASE_ARM64_ZORN" in ref,
        "reference provenance",
    )
    check(
        not subprocess.check_output(["xcrun", "nm", "-u", file]).strip(),
        "unresolved reference kernel",
    )
    core = lab / "UniXNU"
    check(sc.firmware26.revision(core) == sc.firmware26.CORE_PIN, "kit revision")
    subprocess.run(
        ["git", "-C", core, "diff", "--quiet", "HEAD", "--", "kits/XnuPrelink"],
        check=True,
    )
    sys.path.insert(0, str(core / "kits/XnuPrelink"))
    import fileset_match
    from kc_image import Image

    donor = sc.original(
        lab,
        json.loads(
            (base / "Z60U-output/NX721J-iOS26.6.2/checks/ipsw-lock.json").read_bytes()
        ),
    )
    native = (lab / "r9b/final/progress/linked/kernel.macho").read_bytes()
    check(sc.sha(native) == sc.KERNEL, "kernel digest")
    cache = Image(donor)
    closure, meta = sc.dependencies(cache)
    check(meta["entries"] == control["components"]["entries"], "closure")
    pairs = fileset_match.match_images(donor, native, reference_data=ref)
    check(pairs["reference_sha256"] == REFERENCE, "wrong comparison")
    values = sc.imports(cache, Image(native), closure, pairs)
    old = control["reference_scan"]
    check(
        all(
            old[k]["scanned_targets"] == v["scanned_targets"] for k, v in values.items()
        ),
        "inconsistent denominator",
    )
    result = {
        "inputs": {"reference": REFERENCE, "native": sc.KERNEL, "kernelcache": sc.KC},
        "mode": "ZORN RELEASE LTO 16 KiB, comparison only",
        "components": values,
        "prior": old,
        "unresolved_components": [k for k in values if values[k]["unmatched_targets"]],
        "bootable": False,
        "boot_image_generated": False,
        "reference_only": True,
    }
    with tempfile.NamedTemporaryFile("w", dir=report, delete=False) as f:
        json.dump(result, f, indent=2)
        f.write("\n")
    os.replace(f.name, report / "reference-16k.json")
    print("AMFI before", old[sc.AMFI], "after", values[sc.AMFI])


if __name__ == "__main__":
    compare(Path(__file__).resolve().parents[3])
