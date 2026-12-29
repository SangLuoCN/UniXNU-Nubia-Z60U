"""Read-only source inventory and scratch HFSX copy validation."""

import os
import stat
import subprocess
from pathlib import Path

from firmware26 import require


def restore_empty(source, dest):
    src = source / ".file"
    attr = src.lstat()
    require(
        stat.S_ISREG(attr.st_mode) and not stat.S_IMODE(attr.st_mode) and attr.st_size == 0,
        "Unexpected .file",
    )
    path = dest / ".file"
    if not path.exists():
        with path.open("xb"):
            pass
    info = path.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_size == 0 and info.st_nlink == 1, "Invalid .file")
    os.utime(path, ns=(attr.st_atime_ns, attr.st_mtime_ns))
    path.chmod(0)


def copy_os(source, dest):
    result = subprocess.run(
        ["/usr/bin/ditto", source, dest],
        stderr=subprocess.PIPE,
        text=True,
        check=False,
        env=dict(os.environ, LC_ALL="C"),
    )
    if result.returncode:
        err = result.stderr.strip()
        require(
            err in [f"ditto: {source}/{n}: Permission denied" for n in (".file", "./.file")], err[-2000:]
        )
        restore_empty(source, dest)


def validate(src, dst, *, os_volume=False):
    """Compare every path on the source, including symlinks, without following links."""
    pending = [(src, dst)]
    counts = {"directories": 0, "regular": 0, "symlinks": 0, "bytes": 0}
    while pending:
        directory, target = pending.pop()
        counts["directories"] += 1
        for entry in os.scandir(directory):
            orig = entry.stat(follow_symlinks=False)
            path = target / entry.name
            if os_volume and path == dst / "sbin/launchd":
                path = dst / "sbin/launchd.ios"
            current = path.lstat()
            require(
                stat.S_IFMT(orig.st_mode) == stat.S_IFMT(current.st_mode), "Type differs " + entry.path
            )
            if stat.S_ISDIR(orig.st_mode):
                pending.append((Path(entry.path), path))
            elif stat.S_ISLNK(orig.st_mode):
                require(os.readlink(entry.path) == os.readlink(path), "Link differs " + entry.path)
                counts["symlinks"] += 1
            else:
                require(
                    stat.S_ISREG(orig.st_mode) and orig.st_size == current.st_size,
                    "Size differs " + entry.path,
                )
                if orig.st_size:
                    with open(entry.path, "rb") as a, path.open("rb") as b:
                        while buf := a.read(1 << 20):
                            require(buf == b.read(len(buf)), "Content differs " + entry.path)
                        require(not b.read(1), "Trailing data " + entry.path)
                counts["regular"] += 1
                counts["bytes"] += current.st_size
    print("Verified", src.name, counts, flush=True)
    return counts
