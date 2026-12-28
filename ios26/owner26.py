"""Local owner authentication for the HFSX read table, independent of Apple Image4."""

import ctypes
import hashlib
import json
import runpy
import subprocess
import tempfile
import uuid
from pathlib import Path

import sources
from firmware26 import CORE_PIN, call, require, revision, sha
from geometry26 import geometry
from root26 import verify_read_table

TABLE = "verified-root-read-table.bin"


def tools(ref, lab):
    core = lab / "UniXNU"
    kit = core / "kits/VerifiedRoot"
    require(revision(ref) == sources.K80 and revision(core) == CORE_PIN, "Unexpected platform or core")
    k = runpy.run_path(str(ref / "scripts/build-zorn-ios26-kernel.py"))
    pins = json.loads(k["UPSTREAMS_FILE"].read_text())["upstreams"]
    for path, name in [(kit, "VerifiedRoot"), (lab / "mbedtls-3.6.7", "mbedtls")]:
        require(revision(path) == pins[name]["commit"], "Dependency pin: " + name)
        call("git", "-C", path, "diff", "--quiet", "HEAD", "--")
    return k, kit


def host_consumer(ref, lab, work):
    """Compile the actual C verification entry with K80's selected Mbed TLS modules."""
    k, kit = tools(ref, lab)
    mb = lab / "mbedtls-3.6.7"
    inc = k["RAMBLOCK_PATCH_DIR"]
    files = [mb / "library" / (name + ".c") for name in k["MBEDTLS_SOURCES"]]
    files.extend([kit / "src/verified_root.c", inc / "ZornVerifiedRootCrypto26.c"])
    library = work / "read-policy.dylib"
    call(
        "xcrun",
        "--sdk",
        "macosx",
        "clang",
        "-dynamiclib",
        "-O2",
        "-std=gnu11",
        "-I",
        inc,
        "-I",
        kit / "include",
        "-I",
        mb / "include",
        "-I",
        mb / "library",
        '-DMBEDTLS_CONFIG_FILE="ZornVerifiedRootCryptoConfig26.h"',
        *files,
        "-o",
        library,
    )
    entry = ctypes.CDLL(str(library)).zornVerifyRootReadPolicy26
    buf = ctypes.c_char_p
    entry.argtypes = [buf, ctypes.c_size_t, buf, ctypes.c_uint64, buf, ctypes.c_size_t, buf]
    entry.restype = ctypes.c_int

    def check(envelope, anchor, generation, volume, table):
        if len(anchor) != 395 or not 1 <= generation < 1 << 64:
            return False
        return (
            entry(
                envelope,
                len(envelope),
                anchor,
                generation,
                uuid.UUID(str(volume)).bytes,
                len(table),
                hashlib.sha256(table).digest(),
            )
            == 1
        )

    return check


def sign_table(kit, table, key, public, volume, generation, folder):
    """Sign an ordered, already checked table using the pinned producer."""
    require(type(generation) is int and 1 <= generation < 1 << 64, "Bad owner generation")
    require(
        key.is_file() and public.is_file() and not key.samefile(public), "Need separate owner key files"
    )
    producer = runpy.run_path(str(kit / "tools/manifest.py"))
    anchor = producer["public_anchor"](public)
    with table.open("rb") as stream:
        meta = producer["make"](stream, table.stat().st_size, key, public, volume, generation, folder)
    require((folder / "trusted-key.bin").read_bytes() == anchor, "Owner anchor mismatch")
    require(
        meta["image_sha256"] == sha(table) and meta["signature_verified_by_openssl"],
        "Signed table mismatch",
    )
    return anchor


def make_receipt(ref, lab, root, snapshots, key, public, generation):
    """Only accept the actual locally composed and independently re-read 23G90 root."""
    _, kit = tools(ref, lab)
    geom = geometry(ref, snapshots, root)
    bound = lab / "bound-root"
    require(json.loads((bound / "device-geometry.json").read_text()) == geom, "Unbound or changed root")
    receipt = json.loads((root.parent / "root-manifest.json").read_text())
    require(
        receipt.get("verified") == "offline fsck_hfs and read-only remount"
        and receipt["pid1_sha256"] == sha(root.parents[1] / "pid1/init"),
        "Root build receipt mismatch",
    )
    target = bound / "owner-policy"
    require(not target.exists(), "Existing owner policy will not be overwritten")
    volume = uuid.UUID(geom["root_volume_uuid"])
    with tempfile.TemporaryDirectory(dir=bound) as tmp:
        work = Path(tmp)
        policy = work / "policy"
        policy.mkdir()
        table = policy / TABLE
        with root.open("rb") as image, table.open("xb") as hashes:
            for block in iter(lambda: image.read(65536), b""):
                require(len(block) == 65536, "Incomplete 64 KiB read group")
                hashes.write(hashlib.sha256(block).digest())
        verify_read_table(root, table, geom["root_image_sha256"])
        anchor = sign_table(kit, table, key, public, volume, generation, work / "signed")
        (policy / "owner-public.bin").write_bytes(anchor)
        envelope = (work / "signed/manifest.bin").read_bytes()
        require(
            host_consumer(ref, lab, work)(envelope, anchor, generation, volume, table.read_bytes()),
            "K80 rejected the signed read policy",
        )
        (policy / "manifest.bin").write_bytes(envelope)
        manifest = {"path": str(target / "manifest.bin"), "sha256": sha(policy / "manifest.bin")}
        rec = {
            "manifest": manifest,
            "volume_uuid": str(volume),
            "minimum_generation": generation,
            "table_sha256": sha(table),
            "root_sha256": geom["root_image_sha256"],
            "anchor": {
                "path": str(target / "owner-public.bin"),
                "sha256": sha(policy / "owner-public.bin"),
            },
            "verified_root_revision": revision(kit),
            "k80_consumer_verified": True,
        }
        (policy / "receipt.json").write_text(json.dumps(rec, indent=2) + "\n")
        policy.rename(target)
    return target / "receipt.json"


def regression(ref, lab):
    """Compare producers against the pinned consumer. Everything is discarded on exit."""
    k, kit = tools(ref, lab)
    with tempfile.TemporaryDirectory(dir=lab) as name:
        temp = Path(name)
        check = host_consumer(ref, lab, temp)
        volume = uuid.uuid4()
        image = temp / "fixture"
        image.write_bytes(bytes(range(256)) * 65536)
        # This is a nonbootable 16 MiB API test vector, not a disk image.
        env, key, _, _, _ = k["_generate_dev_root_policy"](temp, image, str(volume))
        table = temp / TABLE
        data = table.read_bytes()
        bad = env.read_bytes()
        old = key.read_bytes()
        # The native function consumes exactly 395 bytes from its public input.
        require(len(old) >= 395, "Incomplete K80 test anchor")
        require(not check(bad, old[:395], 1, volume, data), "Upstream changed: review test expectation")
        print("REPRO K80 development producer rejected, envelope", len(bad), "public bytes", len(old))
        private = temp / "fixture-only.pem"
        public = temp / "fixture-public.pem"
        call(
            "openssl",
            "genpkey",
            "-algorithm",
            "RSA",
            "-pkeyopt",
            "rsa_keygen_bits:3072",
            "-out",
            private,
            stderr=subprocess.DEVNULL,
        )
        call("openssl", "pkey", "-in", private, "-pubout", "-out", public)
        anchor = sign_table(kit, table, private, public, volume, 1, temp / "official")
        blob = (temp / "official/manifest.bin").read_bytes()
        require(check(blob, anchor, 1, volume, data), "Native verification failed")
        print(
            "PASS VerifiedRoot producer with original K80 consumer, envelope",
            len(blob),
            "public bytes",
            len(anchor),
        )
        for args in [
            (blob[:-1], anchor, 1, volume, data),
            (blob, anchor, 2, volume, data),
            (blob, anchor, 1, uuid.uuid4(), data),
            (blob, anchor, 1, volume, data[:-1]),
            (blob, anchor, 1, volume, bytes(len(data))),
            (blob, bytes(len(anchor)), 1, volume, data),
        ]:
            require(not check(*args), "Bad input accepted")
        print("PASS truncation, generation, UUID, table length, data and wrong anchor rejected")
        # Exercise the same verifier, receipt path and original K80 object
        # producer in a temporary directory which cannot publish a kernel.
        from root26 import compile_verified

        (temp / "manifest.bin").write_bytes(blob)
        (temp / "anchor.bin").write_bytes(anchor)
        compile_verified(ref, lab, temp, str(volume), 1, sha(table))
