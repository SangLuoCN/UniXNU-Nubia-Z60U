"""NX721J 23G90: host-only, private single-use trial builder. No device access."""

import argparse
import hashlib
import json
import os
import runpy
import shutil
import struct
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path

import check_interrupts
import firmware26 as fw
import package26
import sources
import tree26
import trial_firmware26 as uefi_trial
from firmware26 import call, require, sha

HERE = Path(__file__).resolve().parent
MODE1 = struct.pack("<8sII", b"ZORNGHWD", 1, 0xFFFFFFFE)


def normal_boot_args(value):
    """Remove the one K80 cache-development switch for baseline comparison."""
    return " ".join(
        token for token in value.split()
        if token.partition("=")[0] != "launchd_unsecure_cache"
    )


def title(revision):
    require(revision in ("R3", "R4", "R5", "R6", "R7", "R8", "R9", "R10"), "Unsupported trial revision")
    return f"NX721J 23G90 {revision}"


def read(p):
    return json.loads(p.read_text())


def store(p, data):
    p.write_text(json.dumps(data, indent=2) + "\n")


def validate_menu(menu, primary, backup, revision="R3"):
    require(
        menu["boot"]
        == {
            "timeout": 0,
            "default": "xnu",
            "connect_all": False,
            "on_return": "reset",
            "return_timeout": 8,
        }
        and len(menu["entry"]) == 1
        and menu["entry"][0]["title"] == title(revision)
        and menu["entry"][0]["id"] == "xnu"
        and menu["entry"][0]["type"] == "xnu"
        and menu["entry"][0]["args"] == package26.ARGS,
        "Unexpected one-attempt policy",
    )
    for sector in (primary, backup):
        require(
            sector[0x180:0x190] == MODE1 and b"ZORNTPWR" not in sector, "Wrong watchdog or touch marker"
        )


def verified_properties(ref, lab, original):
    """Translate only corroborated properties, no foreign DRAM, fuse or panel state."""
    reader = runpy.run_path(str(ref / "scripts/build-zorn-ios26-adt.py"))
    old = check_interrupts.nodes(original, ref)
    ch = old["/chosen"]
    spec = reader["build_adt"](
        reader["DEFAULT_SPEC"],
        root_image_sha256=ch["zorn26,root-image-sha256"],
        root_window=ch["zorn26,root-window"],
    )
    model = check_interrupts.nodes(spec, ref)
    live = lab / "hi-ram/recovery-layout.dtb"

    def raw(node, field):
        return subprocess.check_output(["fdtget", "-tx", live, node, field], text=True).split()

    ddr = raw("/memory", "ddr_device_type")
    require(
        ddr == ["8"] and model["/chosen"]["zorn,ddr-device-type"] == struct.pack("<I", 8),
        "DDR source differs",
    )
    for logical, path in [("ufshc", "/soc/ufshc@1d84000"), ("apps-smmu", "/soc/apps-smmu@15000000")]:
        words = [int(s, 16) for s in raw(path, "reg")]
        slots = list(struct.iter_unpack("<QQ", old["/arm-io/" + logical]["reg"]))
        require(
            [(a + 0x1000000, n) for a, n in slots] == list(zip(words[::2], words[1::2], strict=True)),
            "NX register layout changed",
        )
    names = subprocess.check_output(
        ["fdtget", "-ts", live, "/soc/ufshc@1d84000", "reg-names"], text=True
    ).split()
    require(names == ["ufs_mem", "ufs_ice", "ufs_ice_hwkm", "mcq_sqd", "mcq_vs"], "NX register labels")
    display = (lab / "kernel/xnu-src/iokit/Kernel/MiniIOMobileFramebuffer.cpp").read_text()
    import re

    require(
        re.search(r"#define\s+kFBDefaultScale\s+3\b", display)
        and model["/chosen"]["display-scale"]
        == model["/product"]["artwork-scale-factor"]
        == struct.pack("<I", 3)
        and model["/product"]["artwork-device-idiom"] == b"phone\0",
        "Display contract mismatch",
    )
    return {
        "/chosen": {"zorn,ddr-device-type": struct.pack("<I", 8), "display-scale": struct.pack("<I", 3)},
        "/product": {"artwork-scale-factor": struct.pack("<I", 3), "artwork-device-idiom": b"phone\0"},
        "/arm-io/ufshc": {"reg-names": b"".join(n.encode("ascii") + b"\0" for n in names)},
    }


def trial_tree(ref, g, props):
    api = runpy.run_path(str(ref / "scripts/build-zorn-ios26-adt.py"))
    raw = tree26.board_tree(ref, g, single_use=True)
    tree, end = api["parse_adt"](raw)
    require(end == len(raw), "Invalid trial ADT")
    for path, extra in props.items():
        fields = api["find_node"](tree, path)[0]
        require(set(dict(fields)).isdisjoint(extra), "Unexpected duplicate property")
        fields.extend(extra.items())

    def encode(n):
        return api["encode_node"](n[0], [encode(x) for x in n[1]])

    return encode(tree)


def validate_tree(ref, payload, original, expected, props):
    # The existing properties, except the fresh OS seed, must remain identical.
    require(hashlib.sha256(payload).hexdigest() == expected, "Unexpected generated ADT")
    old = check_interrupts.nodes(original, ref)
    current = check_interrupts.nodes(payload, ref)
    require("houji,pac-entropy" not in old["/chosen"], "Expected a non-trial source tree")
    data = current["/chosen"].pop("houji,pac-entropy", b"")
    seed = current["/chosen"].pop("random-seed", b"")
    prior = old["/chosen"].pop("random-seed")
    for path, extra in props.items():
        for name, value in extra.items():
            require(
                name not in old[path] and current[path].pop(name, None) == value,
                "Unverified board property",
            )
    require(current == old, "Trial changed a bound property")
    require(
        len(data) == 80
        and len(seed) == 256
        and seed != prior
        and any(seed)
        and data not in seed
        and data not in prior
        and data not in original
        and len({data[i : i + 16] for i in range(0, 80, 16)}) == 5
        and all(any(data[i : i + 16]) for i in range(0, 80, 16)),
        "Missing or reused trial input",
    )


def firmware_check(arch, ws, ref, zorn, nx, firmware, *, fileset=False):
    volume = nx["fvmain"]((firmware / "SILICIUM_UEFI.fd").read_bytes())
    modules = {}
    offset = (struct.unpack_from("<H", volume, 48)[0] + 7) & ~7
    while offset + 24 <= len(volume) and volume[offset : offset + 24] != b"\xff" * 24:
        size = int.from_bytes(volume[offset + 20 : offset + 23], "little")
        require(24 <= size <= len(volume) - offset, "Broken FFS")
        name = str(uuid.UUID(bytes_le=volume[offset : offset + 16]))
        if volume[offset + 18] != 0xF0:
            require(name not in modules, "Duplicate FV component")
            modules[name] = volume[offset + 24 : offset + size]
        offset = (offset + size + 7) & ~7
    a = modules[nx["APRIORI"]]
    order = [str(uuid.UUID(bytes_le=a[i : i + 16])) for i in range(4, len(a), 16)]
    rng = uefi_trial.RNG_GUID
    require(
        order.count(rng) == 1
        and order.index(nx["REQUIRED"]["Nx721jEmbeddedDxe"])
        < order.index(rng)
        < order.index(nx["REQUIRED"]["Bds"]),
        "RNG dispatch order",
    )
    hashes = {}
    for key, name in [
        ("DarwinBoot", "DarwinBoot26"),
        ("UniXNU", "UniXNU"),
        ("Nx721jEmbeddedDxe", "Nx721jEmbeddedDxe"),
        ("RngDxe", "RngDxe"),
        ("ResetSystemRuntimeDxe", "ResetSystemRuntimeDxe"),
    ]:
        p = arch / "AARCH64" / (key + ".efi")
        raw = p.read_bytes()
        require(
            volume.count(raw) == 1 and (firmware / (name + ".efi")).read_bytes() == raw,
            "Driver not embedded: " + name,
        )
        hashes[name] = sha(p)
    require((firmware / "RngDxe.efi").read_bytes() in modules[rng], "Wrong RNG producer")
    require(
        b"ZORNGHWD" in (firmware / "Nx721jEmbeddedDxe.efi").read_bytes()
        or b"ZORNWDT" in (firmware / "Nx721jEmbeddedDxe.efi").read_bytes(),
        "Missing watchdog",
    )
    db = ws / "core/drivers/DarwinBoot/DarwinBootPkg/Driver"
    if fileset:
        import fileset26

        # Reconstruct the complete expected driver from the pinned K80 source
        # instead of trusting a marker in the EFI or exempting patched files.
        require(fw.revision(ref) == sources.K80, "K80 revision")
        call("git", "-C", ref, "diff", "--quiet", "HEAD", "--")
        with tempfile.TemporaryDirectory() as temporary:
            expected = Path(temporary) / "Driver"
            shutil.copytree(
                ref / "patches/ios26-from-scratch/uefi/darwinboot26/DarwinBootPkg/Driver",
                expected,
            )
            uefi_trial.diagnostics(expected, "R10")
            fileset26.stage(expected)
            for item in expected.iterdir():
                if item.is_file():
                    require(sha(db / item.name) == sha(item), "Driver drift " + item.name)
        require("NX R10:".encode("utf-16-le") in (firmware / "DarwinBoot26.efi").read_bytes(),
                "Missing R10 loader marker")
    else:
        for fname in ["DarwinPacEntropy.h", "DarwinPacFixups.h", "DarwinBootImage.h", "Entry.S"]:
            require(
                sha(db / fname)
                == sha(ref / "patches/ios26-from-scratch/uefi/darwinboot26/DarwinBootPkg/Driver" / fname),
                "Original verification logic changed",
            )
    policy = ws / "core/package/UniXNUPkg/Library/UniXNULib/ReturnPolicy.h"
    require(
        sha(policy) == sha(ref / "patches/ios26-from-scratch/uefi/unixnu-return-policy/ReturnPolicy.h"),
        "Return policy mismatch",
    )
    require(fw.revision(zorn) == uefi_trial.K80_UEFI, "UEFI source changed")
    return {
        "components": hashes,
        "rng_guid": rng,
        "rng_before_bds": True,
        "one_darwinboot": True,
        "k80_return_policy_sha256": sha(policy),
        "k80": fw.revision(ref),
        "k80_uefi": fw.revision(zorn),
    }


def build(base, ws, target, compile_firmware, revision="R3"):
    menu_title = title(revision)
    lab = base / ".local-build/nx26"
    original = base / "Z60U-output/NX721J-iOS26.6.2"
    r2 = base / "Z60U-output/NX721J-23G90-R2"
    ref = base / "references/UniXNU-zorn"
    zorn = base / "references/uefi-zorn"
    uefi = base / "references/UEFI-Nubia-Z60U"
    require(
        fw.revision(ref) == sources.K80
        and fw.revision(uefi) == fw.UEFI_PIN
        and fw.revision(lab / "UniXNU") == fw.CORE_PIN,
        "Upstream revision",
    )
    require(not target.exists(), "Use a fresh private directory, never replace a prior image")
    installed = read(base / "Z60U-output/NX721J-23G90-deploy/deployment.json")
    g = read(original / "geometry/device-geometry.json")
    previous = read(r2 / "boot/verified.json")
    require(
        g == read(lab / "bound-root/device-geometry.json")
        and previous["root_sha256"] == g["root_image_sha256"] == installed["root_sha256"]
        and previous["root_uuid"] == installed["root_volume_uuid"] == g["root_volume_uuid"]
        and installed["root_readback_verified_before_and_after_data"]
        and installed["data_initialized"]
        and installed["gpt_unchanged"]
        and previous["boot_sha256"] == sha(r2 / "boot/boot.img"),
        "Deployment and R2 identity mismatch",
    )
    if revision in ("R5", "R6", "R7", "R8", "R9", "R10"):
        if revision == "R10":
            import capture10 as progress26
        elif revision == "R9":
            import capture9 as progress26
        elif revision == "R8":
            import capture8 as progress26
        elif revision == "R7":
            import capture7 as progress26
        elif revision == "R6":
            import capture26 as progress26
        else:
            import progress26
        ws.mkdir(parents=True, exist_ok=True)
        if compile_firmware:
            progress26.recompile(base, ws, ref)
        progress26.check_kernel(ws / "progress", original, lab)
        original = ws / "progress"
    if compile_firmware:
        ws.mkdir(parents=True, exist_ok=True)
        fw.firmware(ws, ref, uefi, lab / "UniXNU", trial_uefi=zorn, trial_revision=revision)
    arch = ws / "uefi/Build/nx721jPkg/DEBUG_CLANGPDB"
    nx = runpy.run_path(str(uefi / "scripts/nx721j_embedded.py"))
    with tempfile.TemporaryDirectory(dir=target.parent) as tmpdir:
        tmp = Path(tmpdir)
        dest = tmp / "publish"
        dest.mkdir(mode=0o700)
        checks = dest / "checks"
        checks.mkdir()
        fw.publish(arch, uefi, dest)
        for name in ("RngDxe.efi", "ResetSystemRuntimeDxe.efi"):
            shutil.copyfile(arch / "AARCH64" / name, dest / "firmware" / name)
        receipt = firmware_check(arch, ws, ref, zorn, nx, dest / "firmware")
        store(checks / "firmware.json", receipt)
        cd = package26.get_hashes(lab, original, tmp)
        package26.verify_link(lab, original, g, cd)
        folder = tmp / "session"
        folder.mkdir(mode=0o700)
        adt = folder / "kernel.macho.adt"
        baseline = (lab / "bound-root/kernel.macho.adt").read_bytes()
        require(baseline == (r2 / "boot/kernel.macho.adt").read_bytes(), "R2 tree mismatch")
        props = verified_properties(ref, lab, baseline)
        adt.write_bytes(trial_tree(ref, g, props))
        validate_tree(ref, adt.read_bytes(), baseline, sha(adt), props)
        other = trial_tree(ref, g, props)
        a, b = [check_interrupts.nodes(x, ref)["/chosen"] for x in (adt.read_bytes(), other)]
        require(
            all(a[prop] != b[prop] for prop in ("random-seed", "houji,pac-entropy")),
            "Reused random inputs",
        )
        tc = folder / "kernel.macho.trustcache"
        shutil.copyfile(r2 / "boot" / tc.name, tc)
        fat = folder / "payload.img"
        call(
            sys.executable,
            "-B",
            HERE.parent / "scripts/build-nx721j-payload.py",
            "--kernel",
            original / "linked/kernel.macho",
            "--adt",
            adt,
            "--trust-cache",
            tc,
            "--output",
            fat,
            "--edk2-23g90",
            "--nx-trial",
            "--size-mib",
            "192",
            "--timeout",
            "0",
            "--title",
            menu_title,
            *("--kernel-arg=" + s for s in package26.ARGS.split()),
        )
        fd = dest / "firmware/SILICIUM_UEFI.fd"
        img = folder / "boot.img"
        nx["package"](fd, fat, None, None, img)
        info = package26.check_boot(
            ref,
            lab,
            uefi,
            original,
            folder,
            g,
            cd,
            tmp,
            firmware=dest / "firmware",
            trial={"adt_digest": sha(adt), "core": ws / "core", "props": props, "revision": revision},
        )
        if revision in ("R5", "R6", "R7", "R8", "R9", "R10"):
            diagnostic = read(original / "linked/build-manifest.json")
            import entry26
            require(info["kernel"] == entry26.expected(previous["kernel"],diagnostic,original,revision),
                    "Diagnostic kernel contract")
            shutil.copyfile(original / "objects.json", checks / "objects.json")
            shutil.copyfile(original / "linked/build-manifest.json", checks / "kernel.json")
            if revision == "R10":
                # Preserve the bundle index needed by the offline UFS decoder.
                bundles = base / "Z60U-output/NX721J-23G90-R9B/checks/staging.json"
                require(sha(bundles) == "4103b1f6f2d4c58445e20881529e81d120937175db8001b671859818a07c8b3c",
                        "R10 app catalog drift")
                shutil.copyfile(bundles, checks / "staging.json")
        else:
            require(info["kernel"] == previous["kernel"], "Trial kernel identity drift")
        for key in ("components", "trust", "root_sha256", "root_uuid"):
            require(info[key] == previous[key], "Trial identity drift: " + key)
        require(info["args"] == package26.ARGS, "Trial boot arguments drift")
        require(
            normal_boot_args(info["args"]) == normal_boot_args(previous["args"]),
            "Trial baseline boot arguments drift",
        )
        require(
            info["fat_members"][tc.name] == previous["fat_members"][tc.name]
            and info["boot_sha256"] != previous["boot_sha256"],
            "Trust bundle or freshness",
        )
        info.update(
            trial_revision=revision,
            private_single_use=True,
            return_policy_seconds=8,
            loader_failure_hold_seconds=8,
            early_watchdog_seconds=[60, 65],
            kernel_trial_seconds=300,
            efi_rng_provider="EDK II Arm RngDxe",
            boot_local_entropy=True,
            root_installed_on_device="verified before R2",
            recovery_prearmed_on_device="requires fresh check before trial",
        )
        if revision in ("R6", "R7", "R8", "R9", "R10"):
            obj = read(checks / "objects.json")
            info["trace"] = {key: obj[key] for key in
                             ("trial_id", "relative_lba", "absolute_lba", "block_count", "block_size", "preflight")}
        store(folder / "verified.json", info)
        driver = ws / "core/drivers/DarwinBoot/DarwinBootPkg/Driver"
        call(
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
            HERE / "test_trial26.c",
            "-o",
            tmp / "test",
        )
        call(tmp / "test", adt, tc, original / "linked/kernel.macho")
        hi = lab / "hi-ram"
        emap = (
            arch
            / "AARCH64/nx721jPkg/Drivers/Nx721jBootMemoryDxe/Nx721jEmbeddedDxe/OUTPUT/Nx721jEmbeddedDxe.map"
        )
        dmap = arch / "AARCH64/DarwinBootPkg/Driver/DarwinBoot/OUTPUT/DarwinBoot.map"
        call(
            sys.executable,
            "-B",
            HERE / "test_high_efi26.py",
            dest / "firmware/Nx721jEmbeddedDxe.efi",
            emap,
            hi / "recovery-layout.dtb",
            fat,
            checks / "emulator.json",
            "--darwin-map",
            dmap,
            "--iomem",
            hi / "iomem.txt",
            "--uefi",
            uefi,
        )
        rngmap = arch / "AARCH64/SecurityPkg/RandomNumberGenerator/RngDxe/RngDxe/OUTPUT/RngDxe.map"
        call(sys.executable, "-B", HERE / "test_trial_rng26.py", dest / "firmware/RngDxe.efi", rngmap)
        policy = ws / "core/package/UniXNUPkg/Library/UniXNULib"
        call(
            "xcrun",
            "--sdk",
            "macosx",
            "clang",
            "-O2",
            "-Wall",
            "-Werror",
            "-fsanitize=address,undefined",
            "-I",
            policy,
            HERE / "test_return26.c",
            "-o",
            tmp / "check-return",
        )
        call(tmp / "check-return")
        store(
            checks / "adt-changes.json",
            {
                "per_boot": ["random-seed", "houji,pac-entropy"],
                "verified_additions": {k: sorted(m) for k, m in props.items()},
                "r2_properties_preserved_except_random_seed": True,
            },
        )
        call(sys.executable, "-B", HERE / "test_trial_inputs26.py", base)
        # Only the private boot container survives. The ADT and FAT are temporary.
        folder_out = dest / "boot"
        folder_out.mkdir(mode=0o700)
        for name in ["boot.img", "verified.json", "boot.img.json"]:
            (folder / name).rename(folder_out / name)
        (folder_out / "boot.img").chmod(0o600)
        require(not target.exists(), "Output exists")
        dest.rename(target)
        print("PASS private single-use 23G90", revision, info["boot_bytes"], info["boot_sha256"])


if __name__ == "__main__":
    os.umask(0o077)
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--workspace", type=Path, default=HERE.parents[2])
    p.add_argument("--firmware-work", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--build-firmware", action="store_true")
    a = p.parse_args()
    build(a.workspace.resolve(), a.firmware_work.resolve(), a.output.resolve(), a.build_firmware)
