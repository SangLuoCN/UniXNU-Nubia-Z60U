"""Read-only checks on the host build. Export just the public root binding."""

import json
import re
import shutil
import struct
import subprocess
import tempfile
import uuid
from pathlib import Path

import firmware26 as fw
import link26
import owner26
import package26
import root26
import sources
from firmware26 import require, sha


def read(path):
    return json.loads(path.read_text())


def store(path, data):
    tmp = path.with_suffix(".tmp")
    with tmp.open("x") as fp:
        fp.write(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
    tmp.replace(path)


def kernel_layout(kernel, entry):
    # Check the output of ld independently of its options and the Mach-O receipt.
    symbols = subprocess.check_output(["xcrun", "nm", "-n", kernel], text=True)
    required = {
        "__start",
        "_intstack",
        "_excepstack",
        "_bootstrap_pagetables",
        "_zornRootReadKey26",
        "_zornRootReadManifest26",
        "_zornVerifiedRootTable26",
        "_vr_open",
        "_zornVerifyRootReadPolicy26",
        "_zorn26SignedNativeRootMatches",
        "_zorn_ufs_root_attach26",
    }
    addresses = {}
    for line in symbols.splitlines():
        fields = line.split()
        if len(fields) == 3 and fields[2] in required:
            require(fields[2] not in addresses, "Ambiguous kernel symbol")
            addresses[fields[2]] = int(fields[0], 16)
    require(set(addresses) == required and addresses["__start"] == int(entry, 16), "Entry or symbols")
    for name in ("_intstack", "_excepstack", "_bootstrap_pagetables"):
        require(addresses[name] and addresses[name] % 16384 == 0, "Misaligned " + name)
    raw = subprocess.check_output(["xcrun", "otool", "-l", kernel], text=True)
    (bss,) = re.findall(
        r"sectname\s+__bss\s+segname\s+__DATA\s+addr\s+(0x[\da-f]+)\s+size\s+\S+\s+offset\s+\d+\s+align\s+2\^(\d+)",
        raw,
    )
    require(int(bss[0], 16) % 16384 == 0 and int(bss[1]) >= 14, "Bad BSS alignment")
    return {
        "bss": bss[0],
        "bss_alignment": 1 << int(bss[1]),
        "symbols": {k: hex(v) for k, v in addresses.items()},
    }


def public_files(lab, out, g):
    bound = lab / "bound-root"
    verified = root26.bound_data(lab, g)
    policy = bound / "owner-policy"
    target = out / "verified-root"
    rec = read(policy / "receipt.json")
    public = {
        "manifest.bin": rec["manifest"]["sha256"],
        "owner-public.bin": rec["anchor"]["sha256"],
        owner26.TABLE: rec["table_sha256"],
    }
    for field, name in (("anchor", "owner-public.bin"), ("manifest", "manifest.bin")):
        rec[field]["path"] = str(target / name)
    binding = read(verified / "binding.json")
    expected = {policy / name: name for name in public}
    expected.update(
        {verified / name: "verified/" + name for name in [*binding["inputs"], "binding.json"]}
    )
    require(all(sha(policy / name) == digest for name, digest in public.items()), "Policy changed")
    if not target.exists():
        with tempfile.TemporaryDirectory(dir=out) as td:
            folder = Path(td) / "public"
            (folder / "verified").mkdir(parents=True)
            for src, name in expected.items():
                shutil.copyfile(src, folder / name)
            store(folder / "receipt.json", rec)
            folder.rename(target)
    require(
        read(target / "receipt.json") == rec
        and all(sha(src) == sha(target / name) for src, name in expected.items()),
        "Public binding changed",
    )
    headers = lab / "kernel/nx-headers"
    for path in [
        bound / "device-geometry.json",
        *[
            headers / h
            for h in (
                "ZornHfsImage26.h",
                "ZornRootWindow26.h",
                "ZornPlatformGptPins26.h",
                "ZornUnixnu64.h",
            )
        ],
    ]:
        dest = out / "geometry" / path.name
        if not dest.exists():
            shutil.copyfile(path, dest)
        require(sha(path) == sha(dest), "Geometry export changed: " + dest.name)
    require(read(out / "geometry/device-geometry.json") == g, "Wrong geometry")
    return target, rec


def check_policy(ref, lab, out, g, anchor, tmp):
    folder, rec = public_files(lab, out, g)
    trusted = anchor.read_bytes()
    require(
        not anchor.samefile(folder / "owner-public.bin")
        and trusted == (folder / "owner-public.bin").read_bytes(),
        "Independent anchor required",
    )
    vr = read(folder / "verified/verified.json")
    volume = uuid.UUID(g["root_volume_uuid"])
    gen = rec["minimum_generation"]
    table = folder / owner26.TABLE
    signature = (folder / "manifest.bin").read_bytes()
    require(
        uuid.UUID(rec["volume_uuid"]) == volume == uuid.UUID(vr["volume_uuid"])
        and rec["root_sha256"] == g["root_image_sha256"]
        and vr["generation"] == gen
        and vr["trusted_key_sha256"] == sha(anchor)
        and vr["image_sha256"] == sha(table)
        and vr["blocks_verified"] * 4096 == table.stat().st_size
        and vr["real_c_signature_and_block_verification"],
        "Binding mismatch",
    )
    data = table.read_bytes()
    check = owner26.host_consumer(ref, lab, tmp)
    require(check(signature, trusted, gen, volume, data), "C consumer rejected genuine policy")
    tests = {
        "wrong_volume": (signature, trusted, gen, uuid.UUID(int=volume.int ^ 1), data),
        "higher_generation_floor": (signature, trusted, gen + 1, volume, data),
        "damaged_table": (signature, trusted, gen, volume, bytes([data[0] ^ 1]) + data[1:]),
        "truncated_manifest": (signature[:-1], trusted, gen, volume, data),
        "damaged_manifest": (signature[:-1] + bytes([signature[-1] ^ 1]), trusted, gen, volume, data),
    }
    for label, args in tests.items():
        require(not check(*args), "C consumer accepted " + label)
    print("PASS actual K80 consumer and rejection cases", list(tests), flush=True)
    root26.verify_read_table(out / "root/ios26-root.hfsx", table, g["root_image_sha256"])
    print("PASS complete root and all ordered groups", len(data) // 32, flush=True)
    return {
        "generation": gen,
        "groups_64k": len(data) // 32,
        "table_blocks_4k": vr["blocks_verified"],
        "table_sha256": sha(table),
        "anchor_sha256": sha(anchor),
        "rejected": list(tests),
    }


def resolved_inputs(out, layout, g, tmp):
    """Recompute the seven C++ constants and check the three external symbols at their linked VAs."""
    auth = out / "verified-root"
    rec = read(auth / "receipt.json")
    # The host compiler reads the same headers that supplied the board units.
    arrays = {
        "ZornHfsImage26::volume": g["root_hfs_volume_id_hex"],
        "ZornRootWindow26::ImageSha256": g["root_image_sha256"],
        "ZornRootReadUuid26": uuid.UUID(g["root_volume_uuid"]).hex,
        "ZornVerifiedRootTableDigest26": rec["table_sha256"],
    }
    constants = {
        "ZornRootReadManifestBytes26": (auth / "manifest.bin").stat().st_size,
        "ZornRootReadMinimumGeneration26": rec["minimum_generation"],
        "ZornVerifiedRootTableBytes26": (auth / owner26.TABLE).stat().st_size,
    }
    code = [
        '#include "ZornHfsImage26.h"',
        '#include "ZornVerifiedRootSignedPolicy26.h"',
        '#include "ZornVerifiedRootTable26.h"',
    ]
    for var, want in arrays.items():
        value = bytes.fromhex(want)
        code.append(f"static_assert(sizeof({var}) == {len(value)});")
        code.extend(f"static_assert({var}[{i}] == {v});" for i, v in enumerate(value))
    code.extend(f"static_assert({k} == {v}ULL);" for k, v in constants.items())
    source = tmp / "constants.cpp"
    source.write_text(chr(10).join(code) + chr(10))
    fw.call(
        "xcrun",
        "--sdk",
        "macosx",
        "clang++",
        "-std=c++17",
        "-Werror",
        "-I",
        out / "geometry",
        "-I",
        auth / "verified",
        "-fsyntax-only",
        source,
    )
    kernel = (out / "linked/kernel.macho").read_bytes()
    segments = []
    at = 32
    for _ in range(struct.unpack_from("<I", kernel, 16)[0]):
        kind, size = struct.unpack_from("<II", kernel, at)
        if kind == 25:
            va, _, offset, n = struct.unpack_from("<4Q", kernel, at + 24)
            segments.append((va, offset, n))
        at += size
    linked = {}
    for symbol, name in {
        "_zornRootReadKey26": "owner-public.bin",
        "_zornRootReadManifest26": "manifest.bin",
        "_zornVerifiedRootTable26": owner26.TABLE,
    }.items():
        addr = int(layout["symbols"][symbol], 16)
        blob = (auth / name).read_bytes()
        offsets = [
            off + addr - va for va, off, n in segments if va <= addr and addr + len(blob) <= va + n
        ]
        require(
            len(offsets) == 1 and kernel[offsets[0] : offsets[0] + len(blob)] == blob,
            "Linked data differs at " + symbol,
        )
        linked[symbol] = {"offset": offsets[0], "bytes": len(blob), "sha256": sha(auth / name)}
    print("PASS all ten previously missing inputs, including three linked symbol addresses", flush=True)
    return {"constant_arrays": arrays, "constants": constants, "linked_data": linked}


def run(ref, lab, uefi, out, snapshots, anchor):
    require(anchor and anchor.is_file() and anchor.stat().st_size == 395, "Need independent public key")
    require(fw.revision(uefi) == fw.UEFI_PIN, "UEFI pin")
    g = link26.current_inputs(ref, lab, out, snapshots)
    root = read(out / "root/root-manifest.json")
    audit = read(out / "checks/root-audit.json")
    require(
        root["readback"] == audit["readback"]
        and audit["root_sha256"] == g["root_image_sha256"]
        and uuid.UUID(audit["mounted_uuid"]) == uuid.UUID(g["root_volume_uuid"]),
        "Root audit mismatch",
    )
    with tempfile.TemporaryDirectory(dir=lab) as scratch:
        tmp = Path(scratch)
        cd = package26.get_hashes(lab, out, tmp)
        report = package26.check_boot(ref, lab, uefi, out, out / "boot", g, cd, tmp)
        require(report == read(out / "boot/verified.json"), "Boot readback differs from package receipt")
        layout = kernel_layout(out / "linked/kernel.macho", report["kernel"]["entry"])
        require(report["kernel"]["base"] == "0xfffffff006000000", "Unexpected virtual base")
        print("PASS final package, Mach-O symbols, entry, base and 16 KiB alignment", flush=True)
        verification = check_policy(ref, lab, out, g, anchor, tmp)
        resolved = resolved_inputs(out, layout, g, tmp)
    meta = read(out / "linked/build-manifest.json")
    status = {
        "target": "NX721J",
        "os": sources.PROFILE,
        "k80": sources.K80,
        "core": fw.CORE_PIN,
        "uefi": fw.UEFI_PIN,
        "linked_kernel": True,
        "observed_link_inputs": meta["total_objects"],
        "groups": meta["group_counts"],
        "unresolved_count": report["kernel"]["undefined"],
        "unresolved": [],
        "resolved_root_inputs": resolved,
        "layout": layout,
        "kernel_sha256": meta["kernel_sha256"],
        "root_sha256": g["root_image_sha256"],
        "root_uuid": g["root_volume_uuid"],
        "root_bound": True,
        "root_authentication": verification,
        "boot_image_generated": True,
        "boot_sha256": report["boot_sha256"],
        "trust_cache": report["trust"],
        "host_verified": True,
        "device_tested": False,
        "device_boot_confirmed": False,
        "live_gpt_checked": False,
        "recovery_prearmed_on_device": "unknown",
        "root_installed_on_device": "unknown",
        "image4_runtime_verified": False,
        "hardware_pas_verified": False,
        "goodix_bus_connected": False,
    }
    store(out / "checks/status.json", status)
    print("PASS verified release, host only", report["boot_sha256"])
