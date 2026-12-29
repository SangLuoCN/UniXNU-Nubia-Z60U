"""NX721J 23G90 native security profile. Read only inputs and link in isolation."""

import hashlib
import json
import plistlib
import re
import runpy
import struct
import subprocess
import sys
import tempfile
import uuid
import zipfile
from pathlib import Path

import abi26
import early_security26
import inputs
import integration26
import mac_root
import package26
import security26 as sc
from native_trust26 import check, digest

HERE = Path(__file__).resolve().parent
IPSW = "0ca5a8e383df508b464951410e9e8d627ead8454e47b57c21d06a27d0d04598c"
BUNDLE = "14401282fce45c6345fcfaa5d0150c29ea21f55c721c907000d96845001d81a5"
STOCK = ("sbin/launchd.ios",) + tuple(
    "usr/libexec/" + n
    for n in (
        "launchd_cache_loader",
        "amfid",
        "usermanagerd",
        "watchdogd",
        "backboardd",
        "installd",
        "lsd",
    )
)
CUSTOM = "sbin/launchd"


def load(path):
    return json.loads(path.read_bytes())


def save(path, data):
    path.write_text(json.dumps(data, indent=2) + "\n")


def entries(module):
    check(len(module) >= 24, "truncated module")
    version, uid, count = struct.unpack_from("<I16sI", module)
    check(
        version == 2 and any(uid) and count and len(module) == 24 + count * 24,
        "invalid v2 module",
    )
    hashes = [module[n : n + 20].hex() for n in range(24, len(module), 24)]
    check(hashes == sorted(set(hashes)), "noncanonical CDHashes")
    return hashes


def payload(raw, kind):
    body, end = sc.read_item(raw, 0, 48)
    pos = 0
    for value in (b"IM4P", kind, b"1"):
        actual, pos = sc.read_item(body, pos, 22)
        check(actual == value, "unexpected trust cache type or version")
    item, pos = sc.read_item(body, pos, 4)
    check(end == len(raw) and pos == len(body), "trailing bytes")
    entries(item)
    return item


def donor(ipsw, lab):
    lock = inputs.LOCK
    check(
        ipsw.is_file()
        and ipsw.stat().st_size == lock["bytes"]
        and lock["sha256"] == IPSW == inputs.digest(ipsw),
        "IPSW mismatch",
    )
    result = {}
    raw_modules = {}
    with zipfile.ZipFile(ipsw) as z:
        check(
            len(set(z.namelist())) == len(z.namelist()) == lock["zip_members"],
            "archive inventory",
        )
        bm = plistlib.loads(z.read("BuildManifest.plist"))
        check(
            (
                bm["ProductBuildVersion"],
                bm["ProductVersion"],
                bm["SupportedProductTypes"],
            )
            == ("23G90", "26.6.2", ["iPhone18,1"]),
            "wrong release",
        )
        (identity,) = [
            i
            for i in bm["BuildIdentities"]
            if i["Info"]["DeviceClass"] == "v53ap"
            and i["Info"]["Variant"] == "Customer Erase Install (IPSW)"
        ]
        check(
            int(identity["ApChipID"], 0) == 0x8150
            and int(identity["ApBoardID"], 0) == 12,
            "board",
        )
        manifest = identity["Manifest"]
        for key, pin in lock["components"].items():
            check(
                manifest[key]["Info"]["Path"] == pin["member"],
                "manifest mismatch " + key,
            )
        for key, tag, image in (
            ("KernelCache", None, None),
            ("StaticTrustCache", b"trst", "OS"),
            ("Cryptex1,SystemTrustCache", b"trcs", "Cryptex1,SystemOS"),
            ("Cryptex1,AppTrustCache", b"trca", "Cryptex1,AppOS"),
        ):
            path = manifest[key]["Info"]["Path"]
            blob = z.read(path)
            check(
                hashlib.sha384(blob).digest() == manifest[key]["Digest"],
                "manifest digest " + key,
            )
            if key in lock["components"]:
                check(
                    sc.sha(blob)
                    == lock["components"][key]["sha256"]
                    == digest(lab / "ipsw-volumes" / Path(path).name),
                    "staged input changed",
                )
            row = result[key] = {
                "member": path,
                "sha256": sc.sha(blob),
                "manifest_sha384": manifest[key]["Digest"].hex(),
            }
            if tag:
                check(
                    path
                    == "Firmware/" + manifest[image]["Info"]["Path"] + ".trustcache",
                    "volume mismatch",
                )
                m = payload(blob, tag)
                row.update(
                    entries=len(entries(m)),
                    uuid=str(uuid.UUID(bytes=m[4:20])),
                    module_sha256=sc.sha(m),
                    static_boot_module=key
                    in ("StaticTrustCache", "Cryptex1,SystemTrustCache"),
                )
                raw_modules[key] = m
    return raw_modules, result


def modules(blob, original, project):
    check(
        len(blob) >= 12
        and struct.unpack_from("<III", blob) == (2, 12, len(original) + 12),
        "module table",
    )
    first, second = blob[12 : 12 + len(original)], blob[12 + len(original) :]
    check(first == original and len(entries(first)) == 3584, "stock module changed")
    check(
        len(project) == 5 and entries(second) == sorted(project.values()),
        "project identities differ",
    )
    check(
        not set(entries(first)).intersection(entries(second))
        and first[4:20] != second[4:20],
        "ambiguous identity",
    )
    check(sc.sha(blob) == BUNDLE, "bundle differs from R10")
    return first, second


def inspect_files(out, work, caches, project):
    root = out / "root"
    metadata = load(root / "root-manifest.json")
    authorized = [set(entries(m)) for m in caches]
    records = {}
    with tempfile.TemporaryDirectory(dir=work) as t:
        mount = Path(t) / "volume"
        with mac_root.image(root / "ios26-root.hfsx", mount, raw=True):
            for name in (*STOCK, CUSTOM):
                path = mount / name
                check(
                    path.resolve(strict=True) == path and path.is_file(),
                    "invalid root path",
                )
                subprocess.run(["codesign", "--verify", "--strict", path], check=True)
                info = subprocess.check_output(
                    ["codesign", "-dvvv", path], stderr=subprocess.STDOUT, text=True
                )
                (cd,) = re.findall(r"^CDHash=([a-f0-9]{40})$", info, re.MULTILINE)
                index = 2 if name == CUSTOM else 0
                check(cd in authorized[index], "absent from required module: " + name)
                sha = digest(path)
                if name == CUSTOM:
                    check(
                        sha == metadata["pid1_sha256"] and cd == project["pid1"],
                        "wrong PID 1",
                    )
                if name == STOCK[0]:
                    check(
                        sha == metadata["stock_launchd_sha256"], "wrong stock launchd"
                    )
                records[name] = {
                    "sha256": sha,
                    "cdhash": cd,
                    "module": index,
                    "codesign_strict": True,
                }
    return records


def guard(caches, files):
    def array(values):
        return ",\n".join("{" + ",".join(str(x) for x in v) + "}" for v in values)

    check(set(files) == {*STOCK, CUSTOM}, "incomplete startup coverage")
    check(
        len(caches) == 3
        and all(
            files[n]["cdhash"] in entries(caches[files[n]["module"]]) for n in files
        ),
        "unbound startup code identity",
    )
    ids = [m[4:20] for m in caches]
    hashes = [bytes.fromhex(files[n]["cdhash"]) for n in (*STOCK, CUSTOM)]
    check(
        len(set(hashes)) == len(hashes) and all(len(h) == 20 for h in hashes),
        "invalid startup hashes",
    )
    template = """{
    static const uint8_t ids[][16] = { @IDS@ };
    static const uint8_t codes[][20] = { @HASHES@ };
    if (num_static_trust_caches != 2 || num_engineering_trust_caches != 1)
        panic("NX721J requires two original static trust caches");
    for (unsigned i = 0; i < sizeof(ids) / sizeof(ids[0]); ++i) {
        if (check_trust_cache_runtime_for_uuid(ids[i]) != KERN_SUCCESS)
            panic("NX721J missing 23G90 TrustCache module %u", i);
    }
    for (unsigned i = 0; i < sizeof(codes) / sizeof(codes[0]); ++i) {
        TrustCacheQueryToken_t token = {0};
        if (query_trust_cache(kTCQueryTypeStatic, codes[i], &token) != KERN_SUCCESS)
            panic("NX721J unresolved 23G90 boot identity %u", i);
    }
}
"""
    return template.replace("@IDS@", array(ids)).replace("@HASHES@", array(hashes))


def external_workspace(work):
    import os
    import shutil

    volume = work / "volume"
    check(volume.resolve() == volume and volume.is_mount()
          and volume.stat().st_dev != work.stat().st_dev, "missing private build volume")
    check(shutil.disk_usage(volume).free > 2 * (1 << 30), "less than 2 GiB on build volume")
    tmp = volume / "tmp"
    tmp.mkdir(mode=0o700, exist_ok=True)
    check(tmp.resolve() == tmp and tmp.stat().st_uid == os.getuid() and
          tmp.stat().st_mode & 0o077 == 0, "private temporary directory required")
    tempfile.tempdir = str(tmp)
    os.environ["TMPDIR"] = str(tmp)
    return volume


def run(base, ipsw, *, external=False):
    lab = base / ".local-build/nx26"
    output = base / "Z60U-output"
    out = output / "NX721J-iOS26.6.2"
    work = lab / "r11"
    work.mkdir(mode=0o700, parents=True, exist_ok=True)
    if external:
        work = external_workspace(work)
    run_dir = Path(tempfile.mkdtemp(dir=work, prefix="target-"))
    print("Private build:", run_dir, flush=True)
    raw_modules, record = donor(ipsw, lab)
    original = raw_modules["StaticTrustCache"]
    print("PASS 23G90 IPSW, KernelCache and volume-specific TrustCaches", flush=True)
    upstream = lab / "r11/official"
    kit = upstream / "kits/XnuPrelink"
    for repo, pin in [(upstream, OFFICIAL), (kit, PRELINK)]:
        check(sc.firmware26.revision(repo) == pin, "upstream pin")
        subprocess.run(["git", "-C", repo, "diff", "--quiet", "HEAD", "--"], check=True)
    sys.path.insert(0, str(kit))
    import fileset_emit

    check(
        Path(fileset_emit.__file__).resolve().parent == kit,
        "wrong XnuPrelink implementation",
    )
    from kc_image import Image

    donor_image = Image(sc.original(lab, inputs.LOCK))
    _, deps = sc.dependencies(donor_image)
    (meta,) = [
        e
        for e in fileset_emit.prelink_info(donor_image)[1]["_PrelinkInfoDictionary"]
        if e["CFBundleIdentifier"] == sc.AMFI
    ]
    check(meta["OSBundleUUID"].hex() == "3d3aa5e4e7e5367c9aa1a8641026d973", "AMFI UUID")
    amfi = Image(donor_image.data, donor_image.entries[sc.AMFI][1])
    deps.update(
        amfi_uuid=meta["OSBundleUUID"].hex(),
        amfi_symbols=len(amfi.symbols()),
        amfi_function_starts=len(amfi.function_starts()),
        early_initializer_verified=False,
    )
    check(deps["executable_entries"] == 11, "native dependencies")
    bundle = output / "NX721J-23G90-R2/boot/kernel.macho.trustcache"
    with tempfile.TemporaryDirectory(dir=run_dir) as tmp:
        project = package26.get_hashes(lab, out, Path(tmp))
    caches = modules(bundle.read_bytes(), original, project)
    k80 = runpy.run_path(
        str(base / "references/UniXNU-zorn/scripts/package-zorn-ios26-boot.py")
    )
    package26.check_cache(k80, out, bundle, project)
    staged = run_dir / bundle.name
    stock = (original, raw_modules["Cryptex1,SystemTrustCache"])
    (run_dir / "original-static-system.bundle").write_bytes(stock_bundle(*stock))
    combined = (*stock, caches[1])
    staged.write_bytes(board_bundle(*combined))
    check(digest(staged) == BOARD, "stock stage changed")
    files = inspect_files(out, run_dir, combined, project)
    missing = sorted(
        set(project.values()) - set(entries(stock[0])) - set(entries(stock[1]))
    )
    code = guard(combined, files)
    (run_dir / "NX721JTargetTrust26.inc").write_text(code)
    save(
        run_dir / "target.json",
        {
            "ipsw_sha256": IPSW,
            "components": record,
            "dependencies": deps,
            "guard_sha256": sc.sha(code.encode()),
            "baseline_bundle_sha256": BUNDLE,
            "project": project,
            "files": files,
            "target_bundle_sha256": TARGET,
            "target_entries": [len(entries(m)) for m in stock],
            "absent_from_stock": [n for n, h in project.items() if h in missing],
            "stock_modules_unmodified": True,
            "official_revision": OFFICIAL,
            "prelink_revision": PRELINK,
            "board_bundle_sha256": BOARD,
            "project_module_sha256": sc.sha(caches[1]),
            "project_module_unchanged": True,
            "board_entries": [len(entries(m)) for m in combined],
        },
    )
    print("PASS static + project modules, 9 exact signed root identities", flush=True)
    early_security26.host_link(base, run_dir / "native-link", target=code)
    finish(base, run_dir)


PRELINK = "0ac4483f0ae82dda136c6fb831e43ddeb7924c30"
BOARD = "6ebe6642065066e379408b66e5c4c2f15d691a1e4142d50bbe09f6e2a3801a56"
TARGET = "258026d99f9f4f1a963b7e98f476bee4d3ac41816cd0cf201f88bbad4e04ab2b"
OFFICIAL = "c06ca3c49d1a3e18144421c80aa4386181f73b8c"
LAYOUT = "389238acb4e12e5ecdd11295aeb46ade69923439e76483250569e4155046432b"


def stock_bundle(static, system):
    check(
        len(entries(static)) == 3584 and len(entries(system)) == 115,
        "23G90 cache counts",
    )
    data = struct.pack("<III", 2, 12, 12 + len(static)) + static + system
    check(sc.sha(data) == TARGET, "original 23G90 static/system modules required")
    return data


def board_bundle(static, system, project):
    # The first two modules come verbatim from the install manifest. Preserve
    # the existing board module separately without granting any new identity.
    pair = stock_bundle(static, system)
    check(len(entries(project)) == 5, "unexpected board membership")
    data = (
        struct.pack("<IIII", 3, 16, 16 + len(static), 4 + len(pair))
        + pair[12:]
        + project
    )
    check(sc.sha(data) == BOARD, "board bundle drift")
    return data


def runtime_source(lab, source):
    repo = lab / "r11/official"
    patch = repo / "patches/xnu-12377/trustcache-runtime-layout.patch"
    check(
        sc.firmware26.revision(repo) == OFFICIAL and digest(patch) == LAYOUT,
        "upstream layout mismatch",
    )
    with tempfile.TemporaryDirectory() as d:
        path = Path(d) / "bsd/kern/kern_trustcache.c"
        path.parent.mkdir(parents=True)
        path.write_text(source)
        subprocess.run(
            ["/usr/bin/patch", "-s", "-F", "0", "-p1", "-i", str(patch)],
            cwd=d,
            check=True,
        )
        modified = path.read_text()
    check(modified.count("uint64_t reserved[7];") == 1, "unexpected mutable runtime")
    # XNU's stock option is local to this unit. Both original modules are pinned.
    return "#define CONFIG_SECOND_STATIC_TRUST_CACHE 1\n" + modified


def finish(base, work):
    lab = base / ".local-build/nx26"
    link = work / "native-link/linked"
    data = (link / "kernel.macho").read_bytes()
    receipt = load(work / "target.json")
    meta = load(link / "build-manifest.json")
    check(sc.sha(data) == meta["kernel_sha256"], "isolated kernel identity")
    check(
        meta["trust_cdhashes"]
        == {k: v for k, v in receipt["project"].items() if k != "pid1"},
        "project identity",
    )
    check(
        all(bytes.fromhex(r["cdhash"]) in data for r in receipt["files"].values()),
        "guard not linked",
    )
    check(
        all(
            uuid.UUID(receipt["components"][n]["uuid"]).bytes in data
            for n in ("StaticTrustCache", "Cryptex1,SystemTrustCache")
        ),
        "module checks absent",
    )
    import check_interrupts

    tree = lab / "bound-root/kernel.macho.adt"
    nodes = check_interrupts.nodes(tree.read_bytes(), base / "references/UniXNU-zorn")
    check(
        nodes["/chosen"]["amfi-only-platform-code"] == struct.pack("<I", 1)
        and nodes["/chosen/memory-map"]["TrustCache"] == bytes(16),
        "missing AMFI platform policy",
    )
    tc = work / "kernel.macho.trustcache"
    check(
        digest(tc) == BOARD
        and digest(work / "original-static-system.bundle") == TARGET,
        "target bundle drift",
    )
    check(
        b"_NativePrelinkEarlySecurityInit" in data
        and b"NX721J wrong AMFI build" in data,
        "missing AMFI startup hook",
    )
    driver = lab / "r10/integration/fw/core/drivers/DarwinBoot/DarwinBootPkg/Driver"
    tool = work / "parse"
    subprocess.run(
        ["xcrun", "clang", "-O2", "-I", driver, HERE / "test_loader26.c", "-o", tool],
        check=True,
    )
    subprocess.run([tool, tree, tc], check=True)
    subprocess.run([tool, tree, work / "original-static-system.bundle"], check=True)
    import importlib

    kit = lab / "r11/official/kits/XnuPrelink"
    for name in (
        "kc_image",
        "fileset_emit",
        "fileset_layout",
        "fileset_match",
        "fileset_names",
    ):
        check(
            Path(importlib.import_module(name).__file__).resolve().parent == kit,
            "mixed prelink kits",
        )
    shape = placement(lab, work)
    abi26.audit(base, work, work)
    evidence = abi26.integrated(base, work, work, group_targets=True)
    status = integration26.status(evidence)
    status.update(
        adt_platform_only=True,
        trustcache_parser_passed=True,
        target_bundle_sha256=TARGET,
        native_kernel_sha256=sc.sha(data),
        native_guard_linked=True,
        original_amfi_initialized=False,
        runtime_tested=False,
    )
    status.update(
        board_bundle_sha256=BOARD,
        early_init_consumer_linked=True,
        board_module_unchanged=True,
        original_modules_unmodified=True,
    )
    status.update(
        remaining=evidence["remaining"],
        headers_verified=shape["descriptor_check"]["accepted"],
        platform_initializer_qualified=False,
        fixup_chains_complete=False,
    )
    status["blocking_conditions"].append("complete_collection_not_validated")
    save(work / "status.json", status)
    print(json.dumps(status, indent=2))


def placement(lab, work):
    """Rehearse the official collection metadata pass and NX721J segment placement in RAM."""
    import tomllib

    import fileset_emit
    import fileset_layout
    from kc_image import Image

    import native_layout26

    profile = tomllib.loads((HERE / "native-23G90.toml").read_text())
    spec = profile["kernel"]["prelink"]
    tc = profile["payload"]
    check(all(inputs.LOCK[k] == v for k, v in profile["ipsw"].items()), "wrong profile")
    check(
        spec["kernelcache_sha256"] == sc.KC
        and tuple(spec["roots"]) == sc.ROOTS
        and not spec["allow_stubs"]
        and "early_security_init" not in spec,
        "unverified prelink inputs",
    )
    check(
        tc["trust_cache_sha256"] == [BOARD]
        and tc["original_pair_sha256"] == TARGET
        and tc["static_modules"] == ["StaticTrustCache", "Cryptex1,SystemTrustCache"],
        "profile trust pin",
    )
    stock = Image(sc.original(lab, inputs.LOCK))
    native = Image((work / "native-link/linked/kernel.macho").read_bytes())
    closure, original = sc.dependencies(stock)
    plan = native_layout26.native_layout(stock, native, closure)
    rebased, _, dropped = fileset_emit.rebase_collection(
        stock, native.base, closure, None, set(sc.ROOTS)
    )
    check(not set(dropped).intersection(sc.ROOTS), "security service metadata removed")
    check(
        sc.dependencies(rebased)[1] == original,
        "security provider or dependencies changed",
    )
    error = None
    try:
        fileset_layout.Layout(rebased, native, closure, page_size=plan.page_size)
    except ValueError as exc:
        error = str(exc)
    placed, _, _ = fileset_emit.rebase_collection(
        stock, native.base + plan.prefix, closure, None, set(sc.ROOTS)
    )
    metadata = fileset_emit.prelink_info(placed)[1]["_PrelinkInfoDictionary"]
    (item,) = [e for e in metadata if e["CFBundleIdentifier"] == sc.AMFI]
    check(
        uuid.UUID(spec["amfi_uuid"]).bytes == item["OSBundleUUID"],
        "AMFI profile mismatch",
    )
    check("_NativePrelinkEarlySecurityInit" not in item, "unexpected unreviewed entry")
    memory = bytearray(plan.size)
    for seg in native.segments:
        n = seg["filesize"]
        if not n:
            continue
        pos = plan.placements[seg["name"]] - native.base
        memory[pos : pos + n] = native.data[seg["fileoff"] : seg["fileoff"] + n]
    spans = []
    for seg in placed.segments[1:]:
        dest = plan.roots[seg["name"]]
        check(
            dest["va"] == seg["va"] and dest["fileoff"] == seg["fileoff"] + plan.prefix,
            "segment placement",
        )
        off, n = seg["fileoff"], seg["filesize"]
        pos = dest["fileoff"]
        check(
            pos + n <= len(memory) and len(placed.data[off : off + n]) == n,
            "placement overflow",
        )
        memory[pos : pos + n] = placed.data[off : off + n]
        spans.append((pos, n))
    info = {}
    for name in sorted(closure & stock.entries.keys()):
        old = Image(stock.data, stock.entries[name][1])
        new = Image(placed.data, placed.entries[name][1])
        (text,) = [s for s in old.segments if s["name"] == "__TEXT_EXEC"]
        (relocated,) = [s for s in new.segments if s["name"] == "__TEXT_EXEC"]
        a, n = text["fileoff"], text["filesize"]
        pos = relocated["va"] - native.base
        check(
            n > 0
            and pos == a + plan.prefix
            and memory[pos : pos + n] == stock.data[a : a + n],
            "original executable changed: " + name,
        )
        info[name] = {"bytes": n, "sha256": sc.sha(memory[pos : pos + n])}
    check(
        len(info) == 11 and len(memory) == plan.size, "incomplete component placement"
    )
    report = {
        "official_default_layout_error": error,
        "nx721j_span": plan.size,
        "regions": len(plan.roots),
        "stock_segments": len(spans),
        "original_code": info,
        "amfi_personality": original["provider"],
        "amfi_uuid": spec["amfi_uuid"],
        "metadata_passed": True,
        "unresolved_initializer": True,
        "profile_sha256": digest(HERE / "native-23G90.toml"),
        "placement_only": True,
        "executable_emitted": False,
    }
    import collection23g90

    driver = lab / "r10/integration/fw/core/drivers/DarwinBoot/DarwinBootPkg/Driver"
    check(collection23g90.getid(placed) == spec["collection_uuid"], "wrong collection")
    check(
        collection23g90.getid(Image(stock.data, stock.entries["com.apple.kernel"][1]))
        == spec["kernel_uuid"],
        "wrong XNU",
    )
    test = collection23g90.inspect(
        plan, placed, native, closure & stock.entries.keys(), driver
    )
    check(
        test["members"][sc.AMFI]["uuid"] == spec["amfi_uuid"],
        "AMFI Mach-O UUID disagrees with metadata",
    )
    for item in metadata:
        name = item["CFBundleIdentifier"]
        if name in test["members"]:
            check(
                test["members"][name]["uuid"]
                == str(uuid.UUID(bytes=item["OSBundleUUID"])),
                "prelink identity mismatch: " + name,
            )
    report["descriptor_check"] = test
    report["kernel_uuid"] = spec["kernel_uuid"]
    report["collection_uuid"] = spec["collection_uuid"]
    save(work / "placement.json", report)
    return report
