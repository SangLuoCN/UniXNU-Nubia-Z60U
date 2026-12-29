"""Check the local launchd cache using the pinned K80 read-only verifier."""

import ast
import json
import runpy
import subprocess
import tempfile
from pathlib import Path

import firmware26
import mac_root
import package26
import sources
from native_trust26 import check, digest


def verify(base, stage):
    repo = base / "references/UniXNU-zorn"
    check(firmware26.revision(repo) == sources.K80, "K80 revision changed")
    subprocess.run(["git", "-C", repo, "diff", "--quiet", "HEAD", "--"], check=True)
    tools = repo / "patches/storage"
    restore = tools / "ios26-stock-app-view/restore-stock-launchd-cache.py"
    helper = runpy.run_path(str(restore))
    evidence = repo / "docs/evidence/k80-ios26-native-union-offline-2026-11-25.json"
    control = json.loads(evidence.read_bytes())["native_cache_development_control"]
    package = repo / "scripts/package-zorn-ios26-boot.py"
    (arg,) = [
        ast.literal_eval(node.value)
        for node in ast.parse(package.read_text()).body
        if isinstance(node, ast.Assign)
        and getattr(node.targets[0], "id", "") == "DEFAULT_BOOT_ARGS"
    ]
    out = base / "Z60U-output/NX721J-iOS26.6.2"
    stock = json.loads((out / "root/root-manifest.json").read_bytes())["preserved"]
    v = json.loads(
        (base / "Z60U-output/NX721J-23G90-R9B/boot/verified.json").read_bytes()
    )

    def normal(line):
        return all(
            value.partition("=")[0] != "launchd_unsecure_cache"
            for value in line.split()
        )

    cache_development = package26.ARGS.split().count("launchd_unsecure_cache=1") == 1
    check(cache_development, "NX721J package must enable cache development mode")
    check(normal(v["args"]), "unexpected development configuration")
    with tempfile.TemporaryDirectory(dir=stage) as tmp:
        mount = Path(tmp) / "readonly"
        with mac_root.image(out / "root/ios26-root.hfsx", mount, raw=True):
            verified = {}
            for name, key in [
                ("CACHE", "CACHE_SHA256"),
                ("SIGNATURE", "SIGNATURE_SHA256"),
            ]:
                path = mount / helper[name]
                check(path.resolve() == path and path.is_file(), "cache path changed")
                value = digest(path)
                check(
                    value == helper[key] == stock[helper[name]], "stock hash mismatch"
                )
                verified[name] = value
            helper["verify_signature"](
                mount / helper["CACHE"], mount / helper["SIGNATURE"]
            )
    return {
        "k80_revision": sources.K80,
        "verifier": digest(restore),
        "cache": verified,
        "stock_detached_signature_checked": True,
        "r9b_normal_cache_policy": normal(v["args"]),
        "k80_package_default_normal_cache_policy": normal(arg),
        "nx721j_package_cache_development_policy": cache_development,
        "control": {
            k: control[k]
            for k in [
                "boot_tag",
                "native_amfi_qualified",
                "accepted_as_fix",
                "cache_loader_progress_observed",
                "system_apps_restored",
                "status",
            ]
        },
        "evidence_sha256": digest(evidence),
    }


if __name__ == "__main__":
    base = Path(__file__).resolve().parents[3]
    report = base / "Z60U-output/NX721J-23G90-R10-integration"
    report.mkdir(mode=0o700, exist_ok=True)
    result = verify(base, report)
    (report / "k80-control.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))
