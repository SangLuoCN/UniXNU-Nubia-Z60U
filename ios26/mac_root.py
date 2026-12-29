"""Local-only NX721J HFSX composition. Never accepts a disk/device destination."""

import hashlib
import json
import os
import plistlib
import re
import shutil
import subprocess
import tempfile
import uuid
from contextlib import ExitStack, contextmanager
from pathlib import Path

import hfsmeta26
import rootcopy26


def run(*args, capture=False):
    return subprocess.run(
        [str(x) for x in args],
        check=True,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE if capture else None,
    ).stdout


def check(ok, message):
    if not ok:
        raise ValueError(message)


@contextmanager
def image(path, mount=None, *, raw=False, write=False, owners=False):
    path = path.resolve(strict=True)
    check(path.is_file() and not str(path).startswith("/dev/"), "Regular image file required")
    args = ["hdiutil", "attach", "-nobrowse", "-plist"]
    if owners:
        check(not write, "Owner inventory is read-only")
        args.extend(["-owners", "on"])
    if not write:
        args.append("-readonly")
    if raw:
        args += ["-imagekey", "diskimage-class=CRawDiskImage"]
    if mount is None:
        args += ["-nomount"]
    else:
        mount.mkdir()
        args += ["-mountpoint", mount]
    parts = plistlib.loads(run(*args, path, capture=True))["system-entities"]
    dev = parts[0]["dev-entry"]
    try:
        if mount is not None:
            check(
                any(Path(p.get("mount-point", "/")).resolve() == mount.resolve() for p in parts)
                and mount.is_mount(),
                "Unexpected mount location",
            )
        if raw:
            check(re.fullmatch("/dev/disk[0-9]+", dev) and len(parts) == 1, "Expected raw image only")
            attached = plistlib.loads(run("hdiutil", "info", "-plist", capture=True))
            found = [
                im
                for im in attached["images"]
                if im.get("image-path") and Path(im["image-path"]).resolve() == path
            ]
            check(
                len(found) == 1 and [p.get("dev-entry") for p in found[0]["system-entities"]] == [dev],
                "Image/device identity mismatch",
            )
        yield dev
    finally:
        run("hdiutil", "detach", dev)


def local_path(root, name):
    p = root / name
    check(p.resolve().is_relative_to(root.resolve()), "Path escapes mounted volume: " + name)
    return p


def compose(install, work, os_dmg, system_dmg, app_dmg, pid1, resume_os=None):
    """Use K80 placement and var template. Publish only after offline fsck and remount."""
    size = install["ROOT_BYTES"]
    check(size == 32 << 30 and install["BLOCK_BYTES"] == 4096, "Unexpected HFS geometry")
    out = work / "root"
    out.mkdir(exist_ok=True)
    target = out / "ios26-root.hfsx"
    receipt = out / "root-manifest.json"
    check(not target.exists() and not receipt.exists(), "Refusing to replace an existing root")
    if resume_os:
        temp = resume_os.resolve(strict=True)
        check(
            temp.parent == out.resolve() and temp.name.startswith("compose-"),
            "Expected local compose directory",
        )
    else:
        temp = Path(tempfile.mkdtemp(dir=out, prefix="compose-"))
    raw = temp / "root.partial"
    mounts = Path(tempfile.mkdtemp(dir=temp, prefix="mounts-"))
    osvol, sysvol, appvol, dest = [mounts / n for n in ("os", "sys", "app", "result")]
    # Avoid recursive cleanup of any path containing a live mount.
    print("Local workspace", temp, flush=True)
    metadata = hfsmeta26.inventory_sources([os_dmg, system_dmg, app_dmg])
    with ExitStack() as stack:
        for src, mp in [(os_dmg, osvol), (system_dmg, sysvol), (app_dmg, appvol)]:
            stack.enter_context(image(src, mp))
        version = plistlib.loads(
            local_path(osvol, "System/Library/CoreServices/SystemVersion.plist").read_bytes()
        )
        check(
            version.get("ProductVersion") == "26.6.2" and version.get("ProductBuildVersion") == "23G90",
            "OS volume is not the expected 23G90 release",
        )
        check(
            local_path(osvol, "sbin/launchd").is_file() and local_path(osvol, "private/var").is_dir(),
            "Incomplete OS",
        )
        cache_files = [
            "sbin/launchd",
            "System/Library/xpc/launchd.plist",
            "System/Library/xpc/launchd.plist.sig",
        ]
        preserved = {p: install["sha256_file"](local_path(osvol, p)) for p in cache_files}
        check(any(sysvol.iterdir()) and any(appvol.iterdir()), "Empty Cryptex")
        if resume_os:
            check(
                not raw.is_symlink()
                and raw.is_file()
                and raw.stat().st_nlink == 1
                and raw.stat().st_size == size,
                "Invalid scratch volume",
            )
            with raw.open("rb") as f:
                f.seek(1024)
                check(f.read(4) == b"HX\0\5", "Scratch volume is not HFSX")
            with image(raw, mounts / "previous", raw=True):
                old = mounts / "previous"
                check(
                    not (old / "redwood").exists()
                    and not (old / "sbin/launchd.ios").exists()
                    and install["sha256_file"](local_path(old, "sbin/launchd"))
                    == preserved["sbin/launchd"]
                    and install["sha256_file"](local_path(old, "System/Library/xpc/launchd.plist"))
                    == preserved["System/Library/xpc/launchd.plist"],
                    "Incomplete previous OS or different build",
                )
        else:
            used = sum(shutil.disk_usage(m).used for m in (osvol, sysvol, appvol))
            check(
                used < size and shutil.disk_usage(temp).free > used + (1 << 30),
                "Insufficient physical space for the mounted inputs and HFSX metadata",
            )
            with raw.open("xb") as f:
                f.truncate(size)
            with image(raw, raw=True, write=True) as dev:
                check(
                    raw.stat().st_size == size and not raw.is_symlink() and raw.stat().st_nlink == 1,
                    "Unexpected scratch file",
                )
                run("/sbin/newfs_hfs", "-s", "-J", "-b", "4096", "-v", "iOS26Root", dev)
        # Reattach after formatting. Otherwise Disk Arbitration can see stale geometry.
        with image(raw, dest, raw=True, write=True):
            print("Copying OS to HFSX", flush=True)
            if resume_os:
                rootcopy26.restore_empty(osvol, dest)
            else:
                rootcopy26.copy_os(osvol, dest)
            for src, name in [(sysvol, "System/Cryptexes/OS"), (appvol, "System/Cryptexes/App")]:
                print("Copying", name, flush=True)
                dst = local_path(dest, name)
                check(
                    dst.resolve() == dest / "private/preboot/Cryptexes" / Path(name).name,
                    "Unexpected Cryptex destination",
                )
                dst.resolve().mkdir(exist_ok=True, parents=True)
                dst.resolve().parent.chmod(0o755)
                dst.resolve().chmod(0o755)
                run("/usr/bin/ditto", src, dst.resolve(strict=True))
            launchd = local_path(dest, "sbin/launchd")
            stock = local_path(dest, "sbin/launchd.ios")
            check(
                not stock.exists() and not stock.is_symlink() and not launchd.is_symlink(),
                "Unexpected launchd layout",
            )
            install["sha256_file"](launchd)
            launchd.rename(stock)
            rw = local_path(dest, "redwood")
            check(not rw.exists() and not rw.is_symlink(), "Expected clean OS root")
            (rw / "sbin").mkdir(parents=True)
            (rw / "etc").mkdir()
            for name in (rw / "sbin/init", launchd):
                shutil.copy2(pid1, name)
                name.chmod(0o755)
            for sub in [rw, rw / "sbin", rw / "etc"]:
                sub.chmod(0o755)
            (rw / "etc/rc").write_text("exec /sbin/launchd.ios\n")
            install["_generate_var_skel"](osvol, rw / "etc/var.skel", rw)
            mapped = hfsmeta26.patch_template(rw / "etc/var.skel", metadata)
            for f in (rw / "etc/var.skel", rw / "etc/rc"):
                f.chmod(0o644)
    return finalize(
        install, out, temp, mounts, os_dmg, system_dmg, app_dmg, pid1, metadata, preserved, mapped
    )


def finalize(install, out, temp, mounts, os_dmg, system_dmg, app_dmg, pid1, metadata, preserved, mapped):
    raw = temp / "root.partial"
    size = install["ROOT_BYTES"]
    target, receipt = out / "ios26-root.hfsx", out / "root-manifest.json"
    launch_hash = preserved["sbin/launchd"]
    check(not target.exists() and not receipt.exists(), "Already published")
    updates = hfsmeta26.restore(raw, out, metadata)
    del metadata
    print("Offline fsck", flush=True)
    with image(raw, raw=True) as dev:
        run("/sbin/fsck_hfs", "-fn", dev.replace("/dev/disk", "/dev/rdisk"))
    with ExitStack() as stack:
        audit = mounts / "audit"
        stack.enter_context(image(raw, audit, raw=True))
        counts = {}
        for src, name in [(os_dmg, "OS"), (system_dmg, "SystemOS"), (app_dmg, "AppOS")]:
            mp = mounts / ("verify-" + name)
            stack.enter_context(image(src, mp))
            target_dir = (
                audit
                if name == "OS"
                else local_path(
                    audit, "System/Cryptexes/" + ("OS" if name == "SystemOS" else "App")
                ).resolve()
            )
            counts[name] = rootcopy26.validate(mp, target_dir, os_volume=name == "OS")
        for name in ["redwood/sbin/init", "sbin/launchd"]:
            check((audit / name).read_bytes() == pid1.read_bytes(), "PID 1 readback failed")
        check(install["sha256_file"](audit / "sbin/launchd.ios") == launch_hash, "Stock launchd changed")
        for n, digest in preserved.items():
            name = "sbin/launchd.ios" if n == "sbin/launchd" else n
            check(install["sha256_file"](audit / name) == digest, "Changed donor file: " + name)
        check((audit / "redwood/etc/var.skel").stat().st_size > 0, "Missing var template")
        for name in ["OS", "App"]:
            check(any((audit / "System/Cryptexes" / name).iterdir()), "Cryptex missing")
    with raw.open("rb") as f:
        for offset in (1024, size - 1024):
            f.seek(offset)
            check(f.read(4) == b"HX\x00\x05", "Bad HFSX header")
        f.seek(1128)
        vid = f.read(8)
    # HFS UUID v3 naming convention, identical to the pinned reference.
    volume_id = uuid.UUID(
        bytes=hashlib.md5(install["HFS_UUID_NAMESPACE"].bytes + vid).digest(), version=3
    )
    md = {
        "root_image": str(target),
        "root_bytes": size,
        "root_blocks": size // 4096,
        "source_digests": {p.name: install["sha256_file"](p) for p in [os_dmg, system_dmg, app_dmg]},
        "root_hfs_volume_id_hex": vid.hex(),
        "root_volume_uuid": str(volume_id),
        "root_image_sha256": install["sha256_file"](raw),
        "pid1_binary": str(pid1),
        "pid1_sha256": install["sha256_file"](pid1),
        "stock_launchd_sha256": launch_hash,
        "preserved": preserved,
        "readback": counts,
        "catalog_updates": updates,
        "var_template_owners": mapped,
        "verified": "offline fsck_hfs and read-only remount",
        "hardware_tested": False,
    }
    raw.chmod(0o400)
    os.link(raw, target)
    raw.unlink()
    with receipt.open("x") as stream:
        json.dump(md, stream, indent=2)
    for sub in temp.glob("mounts-*"):
        for p in sub.iterdir():
            if p.is_dir() and not p.is_mount() and not p.is_symlink():
                p.rmdir()
    for p in temp.iterdir():
        if p.is_dir() and not p.is_mount() and not p.is_symlink():
            p.rmdir()
    temp.rmdir()
    return md
