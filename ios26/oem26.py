"""Read NX721J LP snapshots without mounting filesystems or opening a device."""

import argparse
import hashlib
import json
import runpy
import struct
import subprocess
import tempfile
import zlib
from pathlib import Path

from firmware26 import require, sha

AVBTOOL = "1f1fddd2764eba76dc659415406062251edcf2eb6b4e83b0f01d0224cd631281"
HERE = Path(__file__).resolve().parent
PROFILE = json.loads((HERE / "nx721j-firmware.json").read_text())
VBMETA = PROFILE["vbmeta_sha256"]
GIB = 1 << 30


def digest(buf):
    return hashlib.sha256(buf).digest()


def checked(b, off):
    require(digest(b[:off] + bytes(32) + b[off + 32 :]) == b[off : off + 32], "LP checksum")


def partitions(image):
    size = image.stat().st_size
    with image.open("rb") as fd:

        def read(start, n):
            require(0 <= start <= size - n, "Image bounds")
            fd.seek(start)
            data = fd.read(n)
            require(len(data) == n, "Truncated image")
            return data

        geom = read(4096, 52)
        require(geom == read(8192, 52) and geom[:8] == struct.pack("<II", 0x616C4467, 52), "LP geometry")
        checked(geom, 8)
        chunk, slots, block = struct.unpack_from("<III", geom, 40)
        require((chunk, slots, block) == (65536, 3, 4096), "Unexpected NX721J geometry")
        result = {}
        for slot in range(slots):
            raw = read(12288 + slot * chunk, chunk)
            require(raw == read(12288 + (slot + slots) * chunk, chunk), "Unequal LP copies")
            require(struct.unpack_from("<IHHI", raw) == (0x414C5030, 10, 2, 256), "LP version")
            checked(raw[:256], 12)
            length = struct.unpack_from("<I", raw, 44)[0]
            tab = raw[256 : 256 + length]
            require(len(tab) == length and digest(tab) == raw[48:80], "LP tables")

            def table(at, width, raw=raw, length=length, tab=tab):
                base, count, step = struct.unpack_from("<III", raw, at)
                require(step == width and base + step * count <= length, "Bad LP descriptor")
                return [tab[x : x + step] for x in range(base, base + step * count, step)]

            (device,) = table(116, 64)
            first, _, _, total, devname, _ = struct.unpack("<QIIQ36sI", device)
            require(devname.rstrip(b"\0") == b"super" and total == size and first >= 2048, "Super device")
            ext = table(92, 24)
            parts = {}
            for row in table(80, 52):
                label, flags, start, n, _group = struct.unpack("<36sIIII", row)
                label = label.rstrip(b"\0").decode("ascii")
                if not n or label not in (
                    "vendor_a",
                    "vendor_b",
                    "odm_a",
                    "odm_b",
                    "vendor_dlkm_a",
                    "vendor_dlkm_b",
                ):
                    continue
                require(label not in parts and start + n <= len(ext), "Partition index")
                regions = []
                for x in ext[start : start + n]:
                    count, typ, at, dev = struct.unpack("<QIQI", x)
                    require(
                        typ == dev == 0 and count > 0 and first <= at <= size // 512 - count,
                        "Nonlinear or invalid extent",
                    )
                    regions.append((at * 512, count * 512))
                last = regions[-1]
                parts[label] = {
                    "extents": regions,
                    "bytes": sum(x[1] for x in regions),
                    "avb_footer": read(sum(last) - 64, 4) == b"AVBf",
                    "flags": flags,
                }
            result[slot] = parts
        return result


def assemble(image, record, target):
    if target.exists():
        require(
            target.is_file() and not target.is_symlink() and target.stat().st_size == record["bytes"],
            "Unexpected existing file",
        )
        # Bind a cached reconstruction to the actual input image, even on retries.
        with image.open("rb") as src, target.open("rb") as cached:
            for at, n in record["extents"]:
                src.seek(at)
                while n:
                    want = min(n, 8 << 20)
                    data = src.read(want)
                    require(
                        len(data) == want and cached.read(want) == data, "LP cache differs from package"
                    )
                    n -= want
        return
    tmp = target.with_suffix(".partial")
    with image.open("rb") as src, tmp.open("xb") as out:
        for at, n in record["extents"]:
            src.seek(at)
            while n:
                chunk = src.read(min(n, 8 << 20))
                require(chunk, "Truncated extent")
                out.write(chunk)
                n -= len(chunk)
    require(tmp.stat().st_size == record["bytes"], "Partition length")
    tmp.rename(target)


def verify(root, work, avbtool):
    image = root / "super.img"
    vb = root / "vbmeta.img"
    require(
        image.is_file() and vb.is_file() and not image.is_symlink() and not vb.is_symlink(),
        "Need local raw firmware files",
    )
    require(sha(avbtool) == AVBTOOL and sha(vb) == VBMETA, "Wrong AVB tool or source package")
    avb = runpy.run_path(str(avbtool))
    obj = avb["ImageHandler"](str(vb), read_only=True)
    _, h, descriptors, _ = avb["Avb"]()._parse_image(obj)
    obj.seek(0)
    blob = obj.read(h.SIZE + h.authentication_data_block_size + h.auxiliary_data_block_size)
    require(
        h.flags == 0 and h.algorithm_type == 2 and avb["verify_vbmeta_signature"](h, blob),
        "vbmeta signature",
    )
    print("PASS packaged vbmeta signature, SHA256_RSA4096, flags=0")
    lp = partitions(image)
    report = {"vbmeta_sha256": sha(vb), "avbtool_sha256": sha(avbtool), "metadata": lp, "verified": {}}
    work.mkdir(parents=True, exist_ok=True)
    for n in ("vendor_boot", "dtbo"):
        (desc,) = [
            x for x in descriptors if isinstance(x, avb["AvbHashDescriptor"]) and x.partition_name == n
        ]
        require(desc.verify(str(root), ".img", {}, obj, False), "AVB mismatch: " + n)
        report["verified"][n] = {"digest": desc.digest.hex(), "size": desc.image_size}
    for name in ("odm", "vendor", "vendor_dlkm"):
        (desc,) = [
            d
            for d in descriptors
            if isinstance(d, avb["AvbHashtreeDescriptor"]) and d.partition_name == name
        ]
        target = work / (name + ".img")
        rec = lp[1][name + "_b"]
        require(rec["avb_footer"] and rec["bytes"] >= desc.image_size + desc.tree_size, "Missing footer")
        print("Assembling", name, "extents", len(rec["extents"]), "bytes", rec["bytes"])
        assemble(image, rec, target)
        require(desc.verify(str(work), ".img", {}, obj, False), "AVB tree mismatch: " + name)
        subprocess.run(["fsck.erofs", "--extract", str(target)], check=True)
        report["verified"][name] = {
            "root_digest": desc.root_digest.hex(),
            "size": desc.image_size,
            "image_sha256": sha(target),
            "slot": 1,
        }
    (work / "source.json").write_text(json.dumps(report, indent=2) + "\n")
    return report


def check_pack(folder):
    require(folder.is_dir() and not folder.is_symlink(), "Missing local NX721J inputs")
    for name, (size, expected) in PROFILE["files"].items():
        file = folder / name
        require(
            file.is_file()
            and file.resolve().is_relative_to(folder.resolve())
            and not file.is_symlink()
            and file.stat().st_size == size
            and sha(file) == expected,
            "NX721J lock mismatch: " + name,
        )
    info = json.loads((folder / "origin.json").read_text())
    require(
        info["vbmeta_sha256"] == VBMETA and info["vendor"] == PROFILE["vendor"], "Wrong donor release"
    )


def extract(root, lab, ref):
    import sources
    from firmware26 import revision

    require(revision(ref) == sources.K80, "K80 source pin")
    work = lab / "oem"
    parts = work / "parts"
    dest = lab / "firmware"
    report = verify(root, parts, work / "avbtool.py")
    import media_dt26

    hw = media_dt26.inspect(root)
    (work / "board-inputs.json").write_text(json.dumps(hw, indent=2) + "\n")
    k = runpy.run_path(str(ref / "scripts/build-zorn-ios26-kernel.py"))
    k80 = json.loads((ref / "native/gpu-owned/firmware-pins.json").read_text())
    original = {Path(v["path"]).name: (v["bytes"], v["sha256"]) for v in k80.values()}
    video = json.loads((ref / "native/video/board/firmware.json").read_text())
    original[video["filename"]] = (video["bytes"], video["sha256"])

    def cat(path):
        return subprocess.check_output(
            ["dump.erofs", "--cat", "--path=" + path, str(parts / "vendor.img")]
        )

    props = dict(
        row.split("=", 1)
        for row in cat("/build.prop").decode().splitlines()
        if "=" in row and not row.startswith("#")
    )
    require(
        props["ro.product.vendor.model"] == PROFILE["model"]
        and props["ro.vendor.build.fingerprint"] == PROFILE["vendor"],
        "Device identity",
    )
    report.update(
        vendor=props["ro.vendor.build.fingerprint"],
        model=PROFILE["model"],
        source="user-provided 9008 bundle",
        files={},
        package_key_verified=True,
        physical_device_trust_verified=False,
        hardware_tested=False,
    )
    with tempfile.TemporaryDirectory(dir=work) as tmp:
        packaged = Path(tmp) / "firmware"
        for rel, (size, h) in PROFILE["files"].items():
            file = packaged / rel
            raw = cat("/firmware/" + file.name)
            require(len(raw) == size and digest(raw).hex() == h, "Unexpected firmware: " + rel)
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_bytes(raw)
            item = {
                "bytes": size,
                "sha256": h,
                "crc32": f"{zlib.crc32(raw):08x}",
                "source": "vendor_b/firmware/" + file.name,
            }
            if file.name in original:
                count, want = original[file.name]
                item.update(
                    k80_bytes=count, k80_sha256=want, identical_to_k80=size == count and h == want
                )
                print(file.name, size, h, "K80 match", item["identical_to_k80"])
            if rel.endswith(".mbn"):
                back = cat("/firmware/" + file.name + ".back")
                require(len(back) == len(raw), "Unexpected backup size")
                count = struct.unpack_from("<H", raw, 44)[0]
                ph = [struct.unpack_from("<8I", raw, 52 + 32 * j) for j in range(count)]
                (meta,) = [x for x in ph if (x[6] & 0x7000000) == 0x2000000]
                require(
                    0 < meta[1] <= len(raw) - meta[4]
                    and raw[: meta[1]] == back[: meta[1]]
                    and raw[meta[1] + meta[4] :] == back[meta[1] + meta[4] :],
                    "Unexplained backup delta",
                )
                item.update(
                    backup_sha256=digest(back).hex(),
                    backup_used=False,
                    backup_differences_only_in_metadata=True,
                    loadable_segments_sha256=digest(
                        b"".join(raw[x[1] : x[1] + x[4]] for x in ph if x[0] == 1)
                    ).hex(),
                )
            report["files"][rel] = item
        zap = packaged / "gpu/gen70900_zap.mbn"
        meta, code, _, m_sha, s_sha = k["_extract_zap_elf_assets"](zap)
        require(
            (m_sha, s_sha) == (PROFILE["zap_metadata_sha256"], PROFILE["zap_segment_sha256"]),
            "Unexpected ZAP parts",
        )
        report["zap"] = {
            "metadata_bytes": len(meta),
            "metadata_sha256": m_sha,
            "metadata_crc32": hex(zlib.crc32(meta)),
            "segment_bytes": len(code),
            "segment_sha256": s_sha,
            "segment_crc32": hex(zlib.crc32(code)),
        }
        mdt = Path(tmp) / "mdt"
        headers = ref / "native/firmware"
        subprocess.run(
            [
                "xcrun",
                "--sdk",
                "macosx",
                "clang",
                "-std=c11",
                "-Wall",
                "-Werror",
                "-fsanitize=address,undefined",
                "-I",
                headers,
                HERE / "test_mdt26.c",
                headers / "QcomMdt.c",
                "-o",
                mdt,
            ],
            check=True,
        )
        report["mdt"] = subprocess.check_output(
            [mdt, zap, packaged / "iris/vpu33_4v.mbn"], text=True
        ).splitlines()
        (packaged / "origin.json").write_text(json.dumps(report, indent=2) + "\n")
        check_pack(packaged)
        if dest.exists():
            check_pack(dest)
            require(
                (dest / "origin.json").read_bytes() == (packaged / "origin.json").read_bytes(),
                "Existing firmware origin differs",
            )
        else:
            packaged.rename(dest)
    return report


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("root", type=Path)
    p.add_argument("lab", type=Path)
    p.add_argument("ref", type=Path)
    a = p.parse_args()
    extract(a.root.resolve(), a.lab.resolve(), a.ref.resolve())
