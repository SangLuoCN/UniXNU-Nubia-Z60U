"""Restore APFS uid/gid on the detached, local, unsealed HFSX scratch image only."""

import itertools
import json
import os
import plistlib
import stat
import struct
import subprocess
import unicodedata
from pathlib import Path

from firmware26 import require


def key(name):
    return unicodedata.normalize("NFD", name)


def load_meta(directory):
    items = {}
    for role, prefix in [
        ("os", ""),
        ("sys", "private/preboot/Cryptexes/OS"),
        ("app", "private/preboot/Cryptexes/App"),
    ]:
        data = json.loads((directory / f"meta-{role}.json").read_text())
        for name, values in data.items():
            items[key((prefix + "/" + name).strip("/"))] = tuple(values[:3])
    for name, mode in [
        ("private/var/db/darwindaemon/Library", None),
        ("private/var/db/sysdiagnose/com.apple.sysdiagnose/.file", None),
    ]:
        if name not in items:
            uid, gid, _ = items[name.rsplit("/", 1)[0]]
            items[name] = (uid, gid, mode)
    if "sbin/launchd" in items:
        items["sbin/launchd.ios"] = items.pop("sbin/launchd")
    return items


def catalog(f, *, volume_blocks=8388608):
    f.seek(1024)
    vol = f.read(512)
    require(
        vol[:4] == b"HX\x00\x05" and struct.unpack_from(">II", vol, 40) == (4096, volume_blocks), "HFSX size"
    )
    require(struct.unpack_from(">I", vol, 4)[0] & 0x100, "Volume is not cleanly unmounted")
    length, _, blocks, start, total = struct.unpack_from(">QIIII", vol, 272)
    require(
        total == blocks
        and length == blocks * 4096
        and 0 < length < 1024**3
        and 0 < start
        and start + blocks < volume_blocks,
        "Unsupported or fragmented catalog",
    )
    offset = start * 4096
    f.seek(offset)
    buf = f.read(length)
    require(len(buf) == length, "Truncated catalog")
    records, head, tail, size = struct.unpack_from(">IIIH", buf, 20)
    require(size in (4096, 8192, 16384, 32768), "Btree node size")
    nodes = set()

    def entries():
        cur = head
        prev = seen = 0
        while cur:
            require(cur not in nodes and (cur + 1) * size <= length, "Catalog node bounds")
            nodes.add(cur)
            base = cur * size
            nxt, back, kind, height, count = struct.unpack_from(">IIbBH", buf, base)
            require(back == prev and kind == -1 and height == 1 and 0 < count < size // 4, "Bad leaf")
            offsets = struct.unpack_from(f">{count + 1}H", buf, base + size - 2 * (count + 1))[::-1]
            require(offsets[0] == 14 and offsets[-1] <= size - 2 * (count + 1), "Bad leaf span")
            for pos, end in itertools.pairwise(offsets):
                require(pos + 10 <= end, "Short key")
                n, parent, chars = struct.unpack_from(">HIH", buf, base + pos)
                require(n == 6 + chars * 2 and pos + n + 4 <= end, "Invalid HFSX key")
                obj = base + pos + n + 2
                typ = struct.unpack_from(">H", buf, obj)[0]
                seen += 1
                if typ in (3, 4):
                    continue
                require(
                    typ in (1, 2) and obj + (88 if typ == 1 else 248) <= base + end, "Bad catalog record"
                )
                name = buf[base + pos + 8 : obj].decode("utf-16-be").replace("/", ":")
                cnid = struct.unpack_from(">I", buf, obj + 8)[0]
                perm = struct.unpack_from(">IIBBHI", buf, obj + 32)
                yield parent, name, cnid, typ, perm, buf[obj + 48 : obj + 56], offset + obj + 32
            prev = cur
            cur = nxt
        require(prev == tail and seen == records, "Missing catalog entries")

    return entries()


def check_fields(path, pos, perm, uid, gid, mode, changes, modes):
    if perm[4] != mode and (
        path not in {"cores", "Library/Caches", "private/var/tmp", "bin/ps"}
        or (perm[4] & ~0o7000) != (mode & ~0o7000)
    ):
        modes.append((path, oct(perm[4]), oct(mode)))
    before = struct.pack(">IIBBH", *perm[:5])
    after = struct.pack(">IIBBH", uid, gid, perm[2], perm[3], mode)
    if before != after:
        changes.append((pos, before, after))


def plan(raw, meta):
    dirs = {1: ""}
    hidden = set()
    inode_directory = None
    changes = []
    hard = {}
    targets = {}
    missing = []
    found = set()
    groups = {}
    modes = []
    with raw.open("rb") as f:
        for parent, name, ident, typ, perm, marker, pos in catalog(f):
            if parent == 2 and name in (
                ".fseventsd",
                ".journal",
                ".journal_info_block",
                ".HFS+ Private Directory Data\r",
                "\0\0\0\0HFS+ Private Data",
                ".Trashes",
                ".Spotlight-V100",
            ):
                hidden.add(ident)
                if name == "\0\0\0\0HFS+ Private Data":
                    require(inode_directory is None and typ == 1, "Invalid inode directory")
                    inode_directory = ident
                continue
            if parent in hidden:
                if typ == 1:
                    hidden.add(ident)
                if parent == inode_directory and name.startswith("iNode") and name[5:].isdigit():
                    require(int(name[5:]) not in targets, "Duplicate backing inode")
                    targets[int(name[5:])] = (pos, perm)
                continue
            require(parent in dirs, "Unrecognized catalog parent " + str(parent))
            path = key((dirs[parent] + "/" + name).strip("/")) if ident != 2 else ""
            if typ == 1:
                dirs[ident] = path
            if path in meta:
                uid, gid, mode = meta[path]
                found.add(path)
            elif path in ("sbin/launchd", "private/preboot/Cryptexes", "redwood") or path.startswith(
                "redwood/"
            ):
                uid = gid = 0
                mode = perm[4]
            else:
                missing.append(path)
                continue
            if mode is None:
                mode = perm[4]
            if marker == b"hlnkhfs+":
                entry = (uid, gid, mode)
                require(entry == hard.setdefault(perm[5], entry), "Disagreeing hardlink metadata")
                # HFS Plus chain records alias the two BSD owner fields to
                # prevLinkID/nextLinkID. Only the backing inode owns metadata.
                continue
            groups[(uid, gid)] = groups.get((uid, gid), 0) + 1
            check_fields(path, pos, perm, uid, gid, mode, changes, modes)
    for idx, (uid, gid, mode) in hard.items():
        require(idx in targets, "Missing backing inode")
        pos, perm = targets[idx]
        check_fields("iNode" + str(idx), pos, perm, uid, gid, mode, changes, modes)
    unseen = set(meta) - found
    print(
        "HFSX",
        len(found),
        "matched,",
        len(unseen),
        "absent,",
        len(changes),
        "owner changes,",
        len(hard),
        "hardlinks,",
        len(missing),
        "unknown,",
        len(modes),
        "mode differences",
        flush=True,
    )
    return changes, missing, sorted(unseen), modes


def patch_template(skel, meta):
    lines = skel.read_text().splitlines()
    mapped = 0
    for i, line in enumerate(lines):
        parts = line.split("\t")
        if parts[0] != "d":
            continue
        require(len(parts) == 5, "Malformed variable directory")
        name = key(parts[4].lstrip("/"))
        entry = meta.get(name)
        if entry:
            uid, gid, mode = entry
            require(mode is None or stat.S_ISDIR(mode), "Template source type")
            parts[1:4] = [f"{stat.S_IMODE(mode):o}" if mode is not None else parts[1], str(uid), str(gid)]
            lines[i] = "\t".join(parts)
            mapped += 1
    require(
        mapped > 0 and any(line.startswith("d\t711\t501\t501\t/private/var/mobile") for line in lines),
        "Missing mobile ownership",
    )
    skel.write_text("\n".join(lines) + "\n")
    require(skel.stat().st_size < (2 << 20), "PID 1 template capacity")
    return mapped


def restore(raw, out, meta):
    # Only ever operate on the detached, writable, single-link regular file
    # in the current host scratch directory. Never edit the donor or a device.
    require(
        raw.resolve() == raw
        and raw.name == "root.partial"
        and raw.parent.name.startswith("compose-")
        and raw.parent.parent == out
        and raw.is_file()
        and raw.stat().st_nlink == 1
        and raw.stat().st_size == 32 << 30
        and stat.S_IMODE(raw.stat().st_mode) == 0o600,
        "Expected scratch file",
    )
    attached = plistlib.loads(subprocess.check_output(["hdiutil", "info", "-plist"]))
    require(
        all(Path(a.get("image-path", "")).resolve() != raw for a in attached["images"]), "Mounted image"
    )
    changes, unknown, absent, modes = plan(raw, meta)
    require(not absent and not unknown, "Unmatched paths " + str((absent[:8], unknown[:8])))
    require(not modes, "Mode discrepancies " + str(modes[:8]))
    with raw.open("r+b") as f:
        for pos, old, new in sorted(changes):
            f.seek(pos)
            require(f.read(len(old)) == old, "Invalid owner record")
            f.seek(pos)
            f.write(new)
        f.flush()
        os.fsync(f.fileno())
    require(not any(plan(raw, meta)), "Catalog readback mismatch")
    return len(changes)


def inventory_sources(images):
    """Read ownership on the actual APFS sources rather than using noowners uid/gid."""
    import tempfile

    import mac_root

    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp).resolve()
        for src, name in zip(images, ("os", "sys", "app"), strict=True):
            p = root / name
            errors = []

            def inaccessible(error, name=name, p=p, errors=errors):
                if (
                    not isinstance(error, PermissionError)
                    or name != "os"
                    or not Path(error.filename).is_relative_to(p)
                ):
                    raise error
                errors.append(str(Path(error.filename).relative_to(p)))

            with mac_root.image(src, p, owners=True):

                def fields(attr):
                    return [attr.st_uid, attr.st_gid, attr.st_mode]

                info = {"": fields(p.lstat())}
                for folder, dirs, files in os.walk(p, followlinks=False, onerror=inaccessible):
                    for entry in dirs + files:
                        path = os.path.join(folder, entry)
                        info[path[len(str(p)) + 1 :]] = fields(os.lstat(path))
                if name == "os":
                    require(
                        info["sbin/launchd"][:2] == [0, 0]
                        and info["private/var/mobile"][:2] == [501, 501],
                        "APFS owners are not visible",
                    )
                print("APFS owners", name, len(info), "inaccessible directories", len(errors), flush=True)
                (root / f"meta-{name}.json").write_text(json.dumps(info))
                del info
        return load_meta(root)
