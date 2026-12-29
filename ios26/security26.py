"""NX721J 23G90 native service integration, host-only. No kext or image is published."""

import ctypes
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import tomllib
from collections import Counter
from pathlib import Path

import firmware26
import native_layout26
import sources
from native_trust26 import check, compile_startup, digest

HERE = Path(__file__).resolve().parent
KERNEL = "7ae50e56db0b61b97811efb16e71f9d0931c0f37b88236184dfa623dd0e43b2c"
IM4P = "ca27ef86c6153f2dc1639fbdb7713ae3fef66b90f8466ac73fa4f6c6a4ce1da7"
KC = "a17cd978b8c20c5a1099d2bbd5a142e5cbc80f36fc85a6676d4b7fa9ea7d6165"
AMFI = "com.apple.driver.AppleMobileFileIntegrity"
ROOTS = (AMFI, "com.apple.kext.CoreTrust", "com.apple.security.AppleImage4")


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def read_item(raw, offset, kind):
    check(0 <= offset <= len(raw) - 2 and raw[offset] == kind, "IM4P type or offset")
    size = raw[offset + 1]
    offset += 2
    if size >= 128:
        n = size - 128
        check(0 < n <= 4 and offset + n <= len(raw) and raw[offset] != 0, "IM4P length")
        size = int.from_bytes(raw[offset : offset + n], "big")
        check(size >= 128, "IM4P non-minimal size")
        offset += n
    check(size <= len(raw) - offset, "IM4P truncated")
    return raw[offset : offset + size], offset + size


def original(lab, lock):
    pin = lock["components"]["KernelCache"]
    check(
        (lock["product"], lock["build"], lock["device_class"])
        == ("iPhone18,1", "23G90", "v53ap")
        and pin["member"] == "kernelcache.release.v53"
        and pin["sha256"] == IM4P,
        "wrong IPSW",
    )
    f = lab / "ipsw-volumes" / pin["member"]
    check(f.stat().st_size == pin["bytes"] == 22036069, "kernelcache length")
    data = f.read_bytes()
    check(sha(data) == IM4P, "kernelcache hash")
    body, end = read_item(data, 0, 0x30)
    tag, p = read_item(body, 0, 22)
    typ, p = read_item(body, p, 22)
    _, p = read_item(body, p, 22)
    packed, _ = read_item(body, p, 4)
    check(
        (end, tag, typ, packed[:4]) == (len(data), b"IM4P", b"krnl", b"bvx2"),
        "wrong payload",
    )
    decode = ctypes.CDLL("/usr/lib/libcompression.dylib").compression_decode_buffer
    decode.argtypes = [
        ctypes.c_void_p,
        ctypes.c_size_t,
        ctypes.c_char_p,
        ctypes.c_size_t,
        ctypes.c_void_p,
        ctypes.c_int,
    ]
    decode.restype = ctypes.c_size_t
    buf = ctypes.create_string_buffer(72712192 + 1)
    n = decode(buf, len(buf), packed, len(packed), None, 0x801)
    check(n == len(buf) - 1, "23G90 unpacked length")
    raw = buf[:n]
    check(sha(raw) == KC, "23G90 unpacked digest")
    return raw


def dependencies(cache):
    import fileset_emit as kit

    entries = kit.prelink_info(cache)[1]["_PrelinkInfoDictionary"]
    index = {e["CFBundleIdentifier"]: e for e in entries}
    closure = kit.dependency_closure(cache, ROOTS)
    for name in ROOTS:
        check(
            name in cache.entries and index[name].get("AppleSecurityExtension") is True,
            "missing native security component " + name,
        )
    check(
        all(x in cache.entries or x.startswith("com.apple.kpi.") for x in closure),
        "required dependency has no original executable",
    )
    provider = index[AMFI]["IOKitPersonalities"]["AppleMobileFileIntegrity"]
    keys = {
        "CFBundleIdentifier": AMFI,
        "IOClass": "AppleMobileFileIntegrity",
        "IOProviderClass": "IOResources",
        "IOResourceMatch": "IOBSD",
        "IOUserClientClass": "AppleMobileFileIntegrityUserClient",
    }
    check(all(provider.get(k) == v for k, v in keys.items()), "different AMFI service")
    return closure, {
        "security_roots": ROOTS,
        "entries": sorted(closure),
        "provider": keys,
        "executable_entries": len(closure & cache.entries.keys()),
    }


def imports(cache, native, closure, pairs, *, observations=None):
    """Count references only. No function redirection, code patching or fallback bindings."""
    import fileset_emit as kit
    from fileset_match import MATCHER_VERSION
    from fileset_names import expected_signature
    from kc_image import Image, scan

    kit.validate_map(cache.data, native.data, pairs)
    check(
        pairs["matcher_version"] == MATCHER_VERSION
        and pairs["matcher_signature"] == expected_signature(pairs),
        "stale matcher",
    )
    linked = {int(addr, 16) for key in ("functions", "data") for addr in pairs[key]}
    ranges = Image(cache.data, cache.entries["com.apple.kernel"][1]).mapped()
    chains = cache.fixups()
    rows = {}
    for name in sorted(closure & cache.entries.keys()):
        module = Image(cache.data, cache.entries[name][1])
        sites = Counter()
        for s in module.segments:
            if s["name"] != "__TEXT_EXEC" or not s["filesize"]:
                continue
            data = cache.data[s["fileoff"] : s["fileoff"] + s["filesize"]]
            pos = 0
            for end, next_pos in kit.inline_data_ranges(data) + [
                (len(data), len(data))
            ]:
                branches, refs, _ = scan(data[pos:end], s["va"] + pos)
                sites.update(
                    target
                    for _, target, _ in branches + refs
                    if kit.inside(ranges, target)
                )
                pos = next_pos
        spans = module.mapped()
        sites.update(
            ptr[0]
            for source, ptr in chains.items()
            if kit.inside(spans, source) and kit.inside(ranges, ptr[0])
        )
        if observations is not None:
            observations[name] = sites.copy()
        unmapped = sites.keys() - linked
        rows[name] = {
            "scanned_targets": len(sites),
            "unmatched_targets": len(unmapped),
            "unmatched_sites": sum(sites[val] for val in unmapped),
        }
    return rows


def inspect_layout(cache, native, closure):
    from fileset_layout import Layout

    try:
        Layout(cache, native, closure, page_size=native_layout26.PAGE)
        old_error = None
    except ValueError as exc:
        old_error = str(exc)
    plan = native_layout26.native_layout(cache, native, closure)
    return {
        "stock_layout_error": old_error,
        "page_size": plan.page_size,
        "prefix": plan.prefix,
        "region_count": len(plan.roots),
        "mapped_bytes": plan.size,
        "native_relocations": native_layout26.check_relocations(plan),
        "native_sizes": {s["name"]: s["size"] for s in native.segments if s["size"]},
        "donor_code_modified": False,
        "layout_only": True,
    }


def run(base, work, report):
    lab = base / ".local-build/nx26"
    core = lab / "UniXNU"
    k80 = base / "references/UniXNU-zorn"
    fw = lab / "r9b/final"
    native_file = fw / "progress/linked/kernel.macho"
    kit = core / "kits/XnuPrelink"
    check(
        firmware26.revision(core) == firmware26.CORE_PIN
        and firmware26.revision(k80) == sources.K80,
        "unexpected source checkout",
    )
    subprocess.run(
        [
            "git",
            "-C",
            core,
            "diff",
            "--quiet",
            "HEAD",
            "--",
            "kits/XnuPrelink",
            "patches/xnu",
        ],
        check=True,
    )
    sys.path.insert(0, str(kit))
    import fileset_match
    import fileset_names
    from kc_image import Image

    lock = json.loads(
        (base / "Z60U-output/NX721J-iOS26.6.2/checks/ipsw-lock.json").read_bytes()
    )
    donor = original(lab, lock)
    raw = native_file.read_bytes()
    check(sha(raw) == KERNEL, "not the local R9B kernel")
    cache, native = Image(donor), Image(raw)
    check(
        cache.kind == 12 and native.kind == 2 and len(cache.entries) == 298,
        "unexpected architecture",
    )
    closure, info = dependencies(cache)
    profile = tomllib.loads((k80 / "board.toml").read_text())["os_overrides"][
        sources.PROFILE
    ]
    check("kernel.prelink" in profile["remove"], "review new upstream prelink profile")
    work.mkdir(parents=True, mode=0o700, exist_ok=True)
    report.mkdir(parents=True, mode=0o700, exist_ok=True)
    stage = compile_startup(lab, work / "native")
    layout = inspect_layout(cache, native, closure)
    # Recompute all matching information in memory using the actual two inputs.
    # No mismatched map, hand-coded address or other OS build is accepted.
    if fileset_names.symbol_bearing(donor):
        pairs = fileset_names.match_by_names(donor, raw)
    else:
        pairs = fileset_match.match_images(donor, raw)
    counts = imports(cache, native, closure, pairs)
    print("AMFI scan", counts[AMFI], flush=True)
    blocked = ["layout_requires_fileset_emission"]
    if any(v["unmatched_targets"] for v in counts.values()):
        blocked.append("unresolved_module_references")
    if "kernel.prelink" in profile["remove"]:
        blocked.append("no_23G90_native_prelink_profile")
    if b"_NativePrelinkEarlySecurityInit" not in raw:
        blocked.append("no_early_security_initializer_support")
    symbols = subprocess.check_output(["xcrun", "nm", "-n", native_file], text=True)
    if "_miniamfi_init" in symbols:
        blocked.append("existing_miniamfi_registration")
        check("_amfi_interface_register" in symbols, "missing compatibility interface")
    provider_source = lab / "kernel/xnu-src/iokit/bsddev/IOKitBSDInit.cpp"
    check(
        'IOService::publishResource("IOBSD");' in provider_source.read_text()
        and "_IOKitBSDInit" in symbols,
        "IOBSD publisher not located",
    )
    info["iobsd_publisher_symbol_present"] = True
    info["iobsd_runtime_status"] = "not_observed"
    driver = fw / "core/drivers/DarwinBoot/DarwinBootPkg/Driver"
    if (
        "U32 (Data + 12) != 2" in (driver / "DarwinBootImage.h").read_text()
        or "DpaRead32(file + 12) != 2" in (driver / "DarwinPacFixups.h").read_text()
    ):
        blocked.append("loader_only_supports_MH_EXECUTE")
    with tempfile.TemporaryDirectory(dir=work) as tmp:
        test = Path(tmp) / "guard-test"
        firmware26.call(
            "xcrun",
            "--sdk",
            "macosx",
            "clang",
            "-O2",
            "-Wall",
            "-Werror",
            "-fsanitize=address,undefined",
            "-I",
            driver,
            HERE / "test_native_trust26.c",
            "-o",
            test,
        )
        firmware26.call(test, native_file)
    check(digest(native_file) == KERNEL, "native image changed")
    result = {
        "board": "NX721J",
        "profile": sources.PROFILE,
        "source_revision": firmware26.CORE_PIN,
        "k80_revision": sources.K80,
        "native_sha256": KERNEL,
        "ipsw_kernelcache_sha256": IM4P,
        "decompressed_sha256": KC,
        "components": info,
        "layout": layout,
        "startup": stage,
        "reference_scan": counts,
        "blocking_conditions": blocked,
        "bootable": False,
        "boot_image_generated": False,
        "phone_access": False,
    }
    with tempfile.NamedTemporaryFile("w", dir=report, delete=False) as f:
        json.dump(result, f, indent=2, ensure_ascii=False)
        f.write("\n")
    os.replace(f.name, report / "prelink.json")
    print("Host preflight only. No boot image. Outstanding:", ", ".join(blocked))
    return result
