"""Independent, host-only readback of the finished NX721J volume."""

import json
import plistlib
import stat
import subprocess
import tempfile
import uuid
from collections import Counter
from pathlib import Path, PurePosixPath

import hfsmeta26
import mac_root
from firmware26 import call, require, sha


def inspect_root(lab, out):
    path = out / "root/ios26-root.hfsx"
    md = json.loads((path.parent / "root-manifest.json").read_text())
    require(
        path.stat().st_size == md["root_bytes"] == 32 << 30 and not path.stat().st_mode & 0o222,
        "Need read-only root",
    )
    record = json.loads((lab / "ipsw-volumes/23G90-mount-check.json").read_text())
    for component in record["components"].values():
        require(component["sha256"] == md["source_digests"][component["output"]], "Donor mismatch")
    for name, digest in record["components"]["OS"]["files"].items():
        require(md["preserved"][name] == digest, "Original file mismatch: " + name)
    images = [
        lab / "ipsw-volumes" / record["components"][name]["output"]
        for name in ("OS", "SystemOS", "AppOS")
    ]
    details = hfsmeta26.inventory_sources(images)
    require(not any(hfsmeta26.plan(path, details)), "HFSX catalog changed")
    report = {
        "entries": len(details),
        "private_var_assigned_parent": [n for n, meta in details.items() if meta[2] is None],
    }
    print("PASS source vs final catalog", len(details), flush=True)
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td).resolve()
        root = tmp / "root"
        with mac_root.image(path, root, raw=True, owners=True):
            info = plistlib.loads(subprocess.check_output(["diskutil", "info", "-plist", str(root)]))
            require(
                not info["WritableVolume"]
                and not info["WritableMedia"]
                and uuid.UUID(info["VolumeUUID"]) == uuid.UUID(md["root_volume_uuid"]),
                "Read-only mounted UUID",
            )
            report["mounted_uuid"] = info["VolumeUUID"]
            report["physical_bytes"] = path.stat().st_blocks * 512
            report["root_sha256"] = md["root_image_sha256"]
            report["readback"] = md["readback"]
            report["stat"] = {}
            for n in (
                "sbin/launchd",
                "sbin/launchd.ios",
                "redwood/sbin/init",
                "redwood/etc/rc",
                "redwood/etc/var.skel",
                "System/Library/xpc/launchd.plist",
                "System/Library/xpc/launchd.plist.sig",
                "Applications/Preferences.app",
                "private/var/mobile",
                "usr/libexec/usermanagerd",
            ):
                f = root / n
                st = f.lstat()
                report["stat"][n] = [st.st_uid, st.st_gid, oct(stat.S_IMODE(st.st_mode))]
                require((st.st_uid, st.st_gid) == details.get(n, (0, 0))[:2], "Owner mismatch at " + n)
            for n in ("sbin/launchd", "redwood/sbin/init"):
                require(
                    sha(root / n) == md["pid1_sha256"] and (root / n).stat().st_mode & 0o111, "Bad PID 1"
                )
                call("codesign", "--verify", "--strict", root / n)
            require(sha(root / "sbin/launchd.ios") == md["stock_launchd_sha256"], "Stock launchd changed")
            call("codesign", "--verify", "--strict", root / "sbin/launchd.ios")
            cache = root / "System/Library/xpc/launchd.plist"
            call("codesign", "--verify", "--strict", "--detached", str(cache) + ".sig", cache)
            report["codesign"] = [
                "launchd.ios",
                "launchd.plist with detached signature",
                "PID 1 in both paths",
            ]
            require(
                (root / "redwood/etc/rc").read_bytes() == b"exec /sbin/launchd.ios\n", "PID 1 handoff"
            )
            skel = root / "redwood/etc/var.skel"
            require(
                0
                < skel.stat().st_size
                < json.loads((out / "pid1/pid1-receipt.json").read_text())["template_capacity"],
                "Template length",
            )
            kinds = Counter()
            resources = []
            directories = {"/private/var"}
            seen = set()
            for line in skel.read_text().splitlines():
                if line.startswith("#"):
                    continue
                fields = line.split("\t")
                kind = fields[0]
                require(len(fields) == {"f": 6, "d": 5, "l": 3}.get(kind), "Invalid template record")
                kinds[kind] += 1
                target = fields[2] if kind == "l" else fields[4]
                require(
                    target.startswith("/private/var/") and ".." not in Path(target).parts,
                    "Unexpected Data path",
                )
                require(
                    target not in seen and str(PurePosixPath(target).parent) in directories,
                    "Duplicate or missing parent in first-boot template: " + target,
                )
                seen.add(target)
                if kind == "d":
                    directories.add(target)
                if kind == "f":
                    resources.append(fields[5].lstrip("/"))
            for name in (
                "containers/Data/Application",
                "containers/Data/System",
                "db/diagnostics/timesync",
                "db/uuidtext",
                "mobile/Library/Preferences",
                "PersonaVolumes",
            ):
                require("/private/var/" + name in directories, "Missing first-boot directory: " + name)
            report["template"] = {
                "bytes": skel.stat().st_size,
                "records": dict(kinds),
                "unique_targets_with_parents": len(seen),
            }
            print("PASS ordered PID 1 template", len(seen), "records and first-boot parent directories")
            for short, role in [("OS", "SystemOS"), ("App", "AppOS")]:
                cp = (root / "System/Cryptexes" / short).resolve(strict=True)
                require(
                    cp == root / "private/preboot/Cryptexes" / short and any(cp.iterdir()), "Cryptex link"
                )
                for name, digest in record["components"][role].get("files", {}).items():
                    require(sha(cp / name) == digest, "Cryptex hash: " + name)
        with mac_root.image(path, tmp / "contents", raw=True):
            # The template source files belong to UID 0. Validate bytes
            # separately from the owners-on pass, just as for the OS copy.
            report["template_sources"] = {}
            for name in resources:
                f = mac_root.local_path(tmp / "contents/redwood", name)
                require(
                    f.is_file() and not f.is_symlink() and f.stat().st_size > 0, "Template input missing"
                )
                plistlib.loads(f.read_bytes())
                report["template_sources"][name] = sha(f)
            require(len(resources) == 2, "Template file count")
    (out / "checks/root-audit.json").write_text(json.dumps(report, indent=2) + "\n")
    print(
        "PASS read-only HFSX mount, owners, UUID, PID 1, stock launchd and cache signatures, Cryptex links"
    )
