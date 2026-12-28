"""NX721J root consumers. Unbound builds deliberately retain undefined data symbols."""

import struct
from pathlib import Path

from firmware26 import require
from geometry26 import geometry
from tree26 import COMPATIBLE, verify


def array(data):
    return ",".join(hex(b) for b in data)


def headers(ref, lab, snapshots, include, root=None):
    geom = geometry(ref, snapshots, root)
    if root is not None:
        bound = lab / "bound-root"
        verify(
            ref,
            (bound / "kernel.macho.adt").read_bytes(),
            (bound / "gen-device-headers/ZornRootWindow26.h").read_text(),
        )
        import json

        require(
            json.loads((bound / "device-geometry.json").read_text()) == geom,
            "Root has changed since binding",
        )
    write_geometry(geom, include)
    if root is not None:
        verify(
            ref, (bound / "kernel.macho.adt").read_bytes(), (include / "ZornRootWindow26.h").read_text()
        )
    binding = bound_data(lab, geom)
    if binding:
        for name in ("ZornVerifiedRootSignedPolicy26.h", "ZornVerifiedRootTable26.h"):
            (include / name).write_bytes((binding / name).read_bytes())
        return geom
    # The actual per-volume headers belong to the signed receipt stage.
    # Declare its exact ABI in the absence of a receipt. No fallback values,
    # recovery policy, weak symbols, or synthetic table go into a kernel.
    (include / "ZornVerifiedRootSignedPolicy26.h").write_text("""#pragma once
#if !defined(ZORN26_SIGNED_ROOT_POLICY) || !defined(ZORN26_SIGNED_NATIVE_ROOT)
#error The NX721J build requires a signed policy and native root checks
#endif
extern "C" const uint8_t zornRootReadManifest26[], zornRootReadKey26[];
extern "C" int zornVerifyRootReadPolicy26(const uint8_t *, size_t, const uint8_t *,
    uint64_t, const uint8_t *, size_t, const uint8_t *);
extern const size_t ZornRootReadManifestBytes26;
extern const uint64_t ZornRootReadMinimumGeneration26;
extern const uint8_t ZornRootReadUuid26[16];
""")
    (include / "ZornVerifiedRootTable26.h").write_text("""#pragma once
extern "C" const uint8_t zornVerifiedRootTable26[];
extern const size_t ZornVerifiedRootTableBytes26;
extern const uint8_t ZornVerifiedRootTableDigest26[32];
""")
    return geom


def verify_read_table(root, table, expected):
    """Independently verify all complete 64 KiB groups and whole-image identity."""
    import hashlib

    size = root.stat().st_size
    require(
        size > 0 and size % 65536 == 0 and table.stat().st_size == size // 65536 * 32,
        "Unexpected root or table length",
    )
    whole = hashlib.sha256()
    with root.open("rb") as f, table.open("rb") as hashes:
        for group in range(size // 65536):
            block = f.read(65536)
            require(
                len(block) == 65536 and hashlib.sha256(block).digest() == hashes.read(32),
                f"Root group mismatch at {group}",
            )
            whole.update(block)
        require(not f.read(1) and not hashes.read(1), "Input changed while checking")
    require(whole.hexdigest() == expected, "Different volume contents")


def verify_policy(ref, lab, root, snapshots, receipt, anchor):
    """Read the owner's signed 23G90 table receipt, never synthesize a policy."""
    import json
    import runpy
    import tempfile
    import uuid

    import sources
    from firmware26 import call, revision, sha

    require(revision(ref) == sources.K80, "K80 revision")
    kit = lab / "UniXNU/kits/VerifiedRoot"
    k = runpy.run_path(str(ref / "scripts/build-zorn-ios26-kernel.py"))
    pins = json.loads(k["UPSTREAMS_FILE"].read_text())["upstreams"]
    require(revision(kit) == pins["VerifiedRoot"]["commit"], "VerifiedRoot revision")
    call("git", "-C", kit, "diff", "--quiet", "HEAD", "--")
    require(anchor.is_file() and anchor.stat().st_size == 395, "Trusted public anchor length")
    g = geometry(ref, snapshots, root)
    rec = json.loads(receipt.read_text())
    require(sha(anchor) == rec["anchor"]["sha256"], "Receipt does not match independent trust anchor")
    manifest = Path(rec["manifest"]["path"])
    require(manifest.is_file() and sha(manifest) == rec["manifest"]["sha256"], "Manifest digest mismatch")
    generation = rec["minimum_generation"]
    require(type(generation) is int and 1 <= generation < 2**64, "Invalid minimum generation")
    require(uuid.UUID(rec["volume_uuid"]) == uuid.UUID(g["root_volume_uuid"]), "Wrong volume identity")
    table = receipt.parent / "verified-root-read-table.bin"
    require(table.is_file() and sha(table) == rec["table_sha256"], "Wrong root read table")
    verify_read_table(root, table, g["root_image_sha256"])
    with tempfile.TemporaryDirectory(dir=lab) as scratch:
        work = Path(scratch)
        for src, name in [(anchor, "anchor.bin"), (manifest, "manifest.bin"), (table, table.name)]:
            (work / name).write_bytes(src.read_bytes())
        require(
            sha(work / "anchor.bin") == rec["anchor"]["sha256"]
            and sha(work / "manifest.bin") == rec["manifest"]["sha256"]
            and sha(work / table.name) == rec["table_sha256"],
            "Input changed during policy check",
        )
        vr = compile_verified(ref, lab, work, g["root_volume_uuid"], generation, rec["table_sha256"])
        # Only data and generated headers move into the consumer. The kernel
        # library implementations remain those from the verified-libraries stage.
        target = lab / "bound-root/verified"
        target.mkdir(exist_ok=False)
        for f in [
            vr / "ZornVerifiedRootPolicyBytes26.o",
            vr / "ZornVerifiedRootTable26.o",
            vr / "ZornVerifiedRootSignedPolicy26.h",
            vr / "ZornVerifiedRootTable26.h",
            work / "verified.json",
        ]:
            (target / f.name).write_bytes(f.read_bytes())
        status = {"root": g["root_image_sha256"], "inputs": {f.name: sha(f) for f in target.iterdir()}}
        (target / "binding.json").write_text(json.dumps(status, indent=2) + "\n")


def bound_data(lab, geom):
    import json

    from firmware26 import sha

    path = lab / "bound-root/verified"
    if not path.exists():
        return None
    record = json.loads((path / "binding.json").read_text())
    require(
        geom["root_bound"] and record["root"] == geom["root_image_sha256"],
        "Signed root belongs to another image",
    )
    expected = {
        "ZornVerifiedRootPolicyBytes26.o",
        "ZornVerifiedRootTable26.o",
        "verified.json",
        "ZornVerifiedRootSignedPolicy26.h",
        "ZornVerifiedRootTable26.h",
    }
    require(
        set(record["inputs"]) == expected
        and all(sha(path / name) == record["inputs"][name] for name in expected),
        "Changed signed binding",
    )
    return path


def compile_verified(ref, lab, work, volume, generation, table_sha):
    """Verify the staged files and inspect the ABI emitted for the actual K80 kernel."""
    import json
    import struct
    import sys

    from firmware26 import call, sha
    from owner26 import TABLE, tools

    k, kit = tools(ref, lab)
    table = work / TABLE
    require(sha(table) == table_sha, "Read table changed before compile")
    prefix = Path("/opt/homebrew/opt/openssl@3")
    rec = {
        "manifest": {},
        "anchor": {},
        "volume_uuid": str(volume),
        "minimum_generation": generation,
        "table_sha256": table_sha,
    }
    library = work / "verified-root.dylib"
    call(
        "xcrun",
        "--sdk",
        "macosx",
        "clang",
        "-std=c11",
        "-Wall",
        "-Wextra",
        "-Werror",
        "-dynamiclib",
        "-I",
        kit / "include",
        "-I",
        prefix / "include",
        kit / "src/verified_root.c",
        kit / "tests/openssl_provider.c",
        "-L",
        prefix / "lib",
        "-lcrypto",
        "-o",
        library,
    )
    call(
        sys.executable,
        kit / "tools/verify_image.py",
        "--library",
        library,
        "--manifest",
        work / "manifest.bin",
        "--trusted-key",
        work / "anchor.bin",
        "--image",
        table,
        "--volume-uuid",
        volume,
        "--minimum-generation",
        generation,
        "--output",
        work / "verified.json",
    )
    from owner26 import host_consumer

    require(
        host_consumer(ref, lab, work)(
            (work / "manifest.bin").read_bytes(),
            (work / "anchor.bin").read_bytes(),
            generation,
            volume,
            table.read_bytes(),
        ),
        "K80 Mbed TLS verifier rejected the owner policy",
    )
    rec["manifest"]["path"] = str(work / "manifest.bin")
    rec["anchor"]["path"] = str(work / "anchor.bin")
    local = work / "receipt.json"
    local.write_text(json.dumps(rec))
    k["stage_verified_root"](
        {"verified_root": kit},
        lab,
        work,
        k["detect_sdk"](None),
        receipt_path=local,
        root_image=None,
        dev_policy=False,
    )
    vr = work / "verified-root-policy"
    for name in [
        "ZornVerifiedRootPolicyBytes26.o",
        "ZornVerifiedRootTable26.o",
        "ZornVerifiedRootSignedPolicy26.h",
        "ZornVerifiedRootTable26.h",
    ]:
        require((vr / name).is_file() and (vr / name).stat().st_size > 0, "Missing signed input " + name)

    raw = (vr / "ZornVerifiedRootPolicyBytes26.o").read_bytes()
    groups = (vr / "ZornVerifiedRootTable26.o").read_bytes()
    for obj in (raw, groups):
        require(
            struct.unpack_from("<4I", obj) == (0xFEEDFACF, 0x100000C, 0xC0000002, 1),
            "Unexpected kernel policy object type",
        )
    require(
        (work / "manifest.bin").read_bytes() in raw and (work / "anchor.bin").read_bytes() in raw,
        "Policy bytes not found in compiled object",
    )
    require(table.read_bytes() in groups, "Read table not embedded intact")
    print("PASS dual host verification, arm64e.kernel metadata and compiled policy readback")
    return vr


def write_geometry(geom, include):
    """Generate the exact C++ headers consumed by the two board objects."""
    index = geom["root_mdev_index"]
    start = geom["root_absolute_byte_start"]
    size = geom["root_bytes"]
    volume = "extern const uint8_t volume[8];"
    digest = "extern const uint8_t ImageSha256[32];"
    if geom["root_bound"]:
        vid = bytes.fromhex(geom["root_hfs_volume_id_hex"])
        sha = bytes.fromhex(geom["root_image_sha256"])
        require(len(vid) == 8 and any(vid) and len(sha) == 32 and any(sha), "Root identity")
        volume = "constexpr uint8_t volume[8]={" + array(vid) + "};"
        digest = "constexpr uint8_t ImageSha256[] = {" + array(sha) + "};"
    win = struct.pack("<QQI", start, size, index)
    (include / "ZornRootWindow26.h").write_text(f"""#pragma once
#include <stdint.h>
namespace ZornRootWindow26 {{
constexpr int MdevIndex={index};
constexpr uint64_t AbsoluteByteStart={start}ULL;
constexpr uint64_t Bytes={size}ULL;
constexpr uint8_t WindowBytes[] = {{{array(win)}}};
constexpr uint8_t NativeCompatible[] = {{{array(COMPATIBLE)}}};
{digest}
static_assert(sizeof(ImageSha256)==32 && sizeof(WindowBytes)==20);
}}
""")
    (include / "ZornHfsImage26.h").write_text(f"""#pragma once
#include <stdint.h>
#include <stddef.h>
#include "ZornRootWindow26.h"
namespace ZornHfsImage26 {{
constexpr uint64_t Bytes=ZornRootWindow26::Bytes;
constexpr uint64_t Start=ZornRootWindow26::AbsoluteByteStart;
static_assert((Start & 4095)==0 && ((Start+Bytes-1)>>12)<=0xffffffffULL);
{volume}
static inline bool window(int index,uint64_t start,uint64_t bytes) {{
    return index==ZornRootWindow26::MdevIndex && start==Start && bytes==Bytes;
}}
static inline uint32_t be32(const uint8_t *p) {{
    return uint32_t(p[0])<<24 | uint32_t(p[1])<<16 | uint32_t(p[2])<<8 | p[3];
}}
static inline bool header(const uint8_t *page, size_t size) {{
    if (!page || size<1136 || page[1024]!='H' || page[1025]!='X' ||
        page[1026] || page[1027]!=5 || be32(page+1064)!=4096 || be32(page+1068)!=Bytes/4096)
        return false;
    for (unsigned i=0;i<sizeof(volume);++i) if (page[1128+i]!=volume[i]) return false;
    return true;
}}
}}
""")
