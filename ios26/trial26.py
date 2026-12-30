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
import k80_identity26 as k80
import firmware26 as fw
import package26
import sources
import tree26
import trial_firmware26 as uefi_trial
from firmware26 import call, require, sha

HERE = Path(__file__).resolve().parent
MODE1 = struct.pack("<8sII", b"ZORNGHWD", 1, 0xFFFFFFFE)


def normal_boot_args(value, no_timeout=False, gpu_prepare=False, surface_sync=False, isolated=False, ram_trace=False):
    """Normalize explicitly audited trial options for the R2 comparison."""
    if ram_trace:
        if not isolated:
            import p0_26
            value=p0_26.strip_verified(value)
        from ram_trace26 import FLAG
        require(value.split().count(FLAG)==1, "Trace selector count")
        value = " ".join(t for t in value.split() if t != FLAG)
        if not isolated:
            from resume_cow26 import ARG
            require(value.split().count(ARG)==1 and "zorn26_data_write" not in value,"COW argument conflict")
            value=value.replace(ARG,"zorn26_data_write=1")
    if isolated:
        from setup_ram26 import SELECTOR
        require(value.split().count(SELECTOR)==1 and "zorn26_data_write" not in value,
                "Ambiguous Data arguments")
        value=value.replace(SELECTOR,"zorn26_data_write=1")
    if gpu_prepare:
        value = " ".join(t for t in value.split() if t not in ("nx721j-gpu-prepare=1","zorn26_owned_clocks=1"))
    if surface_sync:
        value = " ".join(t for t in value.split() if t != package26.SURFACE_SYNC_ARG)
    if no_timeout:
        value = value.replace("zorn26_trial_seconds=0", "zorn26_trial_seconds=300")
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


def validate_menu(menu, primary, backup, revision="R3", no_timeout=False, gpu_prepare=False, surface_sync=False, isolated=False, ram_trace=False):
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
        and menu["entry"][0]["args"] == package26.boot_args(no_timeout,gpu_prepare,surface_sync,isolated,ram_trace),
        "Unexpected one-attempt policy",
    )
    for sector in (primary, backup):
        require(
            sector[0x180:0x190] == MODE1 and b"ZORNTPWR" not in sector, "Wrong watchdog or touch marker"
        )


def verified_properties(ref, lab, original, *, network_identity=False, ui_identity=False, k80_identity=False):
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
    props = {
        "/chosen": {"zorn,ddr-device-type": struct.pack("<I", 8), "display-scale": struct.pack("<I", 3)},
        "/product": {"artwork-scale-factor": struct.pack("<I", 3), "artwork-device-idiom": b"phone\0"},
        "/arm-io/ufshc": {"reg-names": b"".join(n.encode("ascii") + b"\0" for n in names)},
    }
    if network_identity:
        import network_identity26

        geometry = read(lab / "bound-root/device-geometry.json")
        props["/chosen"].update(network_identity26.properties(ref, geometry))
    if ui_identity:
        import ui_identity26

        props["/"] = ui_identity26.properties(ref)
        for path, extra in ui_identity26.layout_properties(ref).items():
            props.setdefault(path, {}).update(extra)
    if k80_identity:
        require(network_identity and ui_identity, "K80 platform requires a complete NX721J phone profile")
        k80.extend(ref,props)
        import p0_26
        if p0_26.handoff():
            import scanout_handoff26
            scanout_handoff26.reserve(props["/chosen"])
    return props


def trial_tree(ref, g, props):
    api = runpy.run_path(str(ref / "scripts/build-zorn-ios26-adt.py"))
    raw = tree26.board_tree(ref, g, single_use=True)
    tree, end = api["parse_adt"](raw)
    require(end == len(raw), "Invalid trial ADT")
    if "/" in props:
        import ui_identity26

        ui_identity26.check_layout(ref, props)
    for path, extra in props.items():
        node = api["find_node"](tree, path)
        if node is None:
            import ui_identity26

            require(path == "/buttons" and "/" in props
                    and extra == ui_identity26.BUTTON_PROPERTIES, "Unexpected new UI node")
            tree[1].append((list(extra.items()), []))
            continue
        fields = node[0]
        if k80.selected(props):
            k80.strip_original(path, fields)
        if path == "/":
            import ui_identity26

            ui_identity26.check_properties(ref, extra, dict(fields))
            fields[:] = [(key, value) for key, value in fields if key != "model"]
        else:
            require(set(dict(fields)).isdisjoint(extra), "Unexpected duplicate property")
        fields.extend(extra.items())

    def encode(n):
        return api["encode_node"](n[0], [encode(x) for x in n[1]])

    return encode(tree)


def validate_tree(ref, payload, original, expected, props):
    # Validate additions and the explicit K80 UI model replacement independently.
    require(hashlib.sha256(payload).hexdigest() == expected, "Unexpected generated ADT")
    old = check_interrupts.nodes(original, ref)
    current = check_interrupts.nodes(payload, ref)
    require("houji,pac-entropy" not in old["/chosen"], "Expected a non-trial source tree")
    data = current["/chosen"].pop("houji,pac-entropy", b"")
    seed = current["/chosen"].pop("random-seed", b"")
    prior = old["/chosen"].pop("random-seed")
    if k80.selected(props):
        k80.restore_original(ref,current,old)
    if "/" in props:
        import ui_identity26

        ui_identity26.check_layout(ref, props)
    for path, extra in props.items():
        if path == "/":
            import ui_identity26

            ui_identity26.check_properties(ref, extra, old[""])
            require(all(current[""].pop(name, None) == value for name, value in extra.items()),
                    "UI identity mismatch")
            current[""]["model"] = old[""]["model"]
            if k80.selected(props):
                current[""]["compatible"] = old[""]["compatible"]
            continue
        if path not in old:
            import ui_identity26

            require(path == "/buttons" and "/" in props
                    and extra == ui_identity26.BUTTON_PROPERTIES
                    and current.pop(path, None) == extra, "Unexpected phone UI node")
            continue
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
    import p0_26
    display_proof={}
    if p0_26.handoff():
        import scanout_handoff26
        display_proof['display_handoff']=scanout_handoff26.verify_build(ws,arch)
    policy = ws / "core/package/UniXNUPkg/Library/UniXNULib/ReturnPolicy.h"
    require(
        sha(policy) == sha(ref / "patches/ios26-from-scratch/uefi/unixnu-return-policy/ReturnPolicy.h"),
        "Return policy mismatch",
    )
    require(fw.revision(zorn) == uefi_trial.K80_UEFI, "UEFI source changed")
    return {
        **display_proof,
        "components": hashes,
        "rng_guid": rng,
        "rng_before_bds": True,
        "one_darwinboot": True,
        "k80_return_policy_sha256": sha(policy),
        "k80": fw.revision(ref),
        "k80_uefi": fw.revision(zorn),
    }


def build(base, ws, target, compile_firmware, revision="R3", no_timeout=False, network_identity=False, migration_resume=False, ui_identity=False, touch_gpio=False, metal_mount=False, gpu_prepare=False, surface_sync=False, iphone_display=False, buddy=None, isolated=False, ram_trace=False, k80_identity=False):
    require(not k80_identity or (ram_trace and ui_identity and gpu_prepare and iphone_display),"K80 requires RAM2 diagnostics")
    import p0_26
    require(not ram_trace or ((isolated or (k80_identity and not buddy and revision=="R10" and metal_mount)) and no_timeout and surface_sync==(isolated or not p0_26.snapshot())),"Wrong trace profile")
    require(not isolated or (revision=="R10" and not buddy and migration_resume and iphone_display
                             and metal_mount and gpu_prepare), "Wrong isolated Data build")
    require(not buddy or (revision == "R10" and iphone_display and metal_mount), "Wrong Buddy build")
    menu_title = title(revision)
    require(not no_timeout or revision == "R10", "Unlimited mode requires R10")
    require(not ui_identity or (revision == "R10" and migration_resume and network_identity),
            "UI compatibility requires the retained R10 migration/network profile")
    if ui_identity:
        import ui_identity26
        require(ui_identity26.SYSTEM_MODEL!=b'iPhone18,1\0' or iphone_display,
                'The requested iPhone 17 Pro model requires its matching display object')
    require(not surface_sync or (revision=="R10" and migration_resume and gpu_prepare),
            "Surface sync requires the measured R10 GPU-tree comparison profile")
    args = package26.boot_args(no_timeout,gpu_prepare,surface_sync,isolated,ram_trace)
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
        progress26.check_kernel(ws / "progress", original, lab, **({"ram_trace": True} if ram_trace else {}))
        if no_timeout:
            import timeout26

            timeout26.check_kernel(ref, lab, ws / "progress")
        else:
            require(not (ws / "progress/no-timeout.json").exists(), "Unlimited kernel requires explicit mode")
        if migration_resume:
            import migration26

            migration26.check_kernel(base, ws / "progress")
        else:
            require(not (ws / "progress/migration-resume.json").exists(), "Migration kernel requires explicit mode")
        if touch_gpio:
            import touch_gpio26

            require(ui_identity, "Touch runtime requires UI identity")
            touch_gpio26.check_kernel(base, ws / "progress")
        else:
            require(not (ws / "progress/touch-gpio.json").exists(), "Touch runtime needs explicit mode")
        if metal_mount:
            import metal_mount26
            require(migration_resume and touch_gpio,"Metal mount requires current device integration")
            metal_mount26.check_kernel(base,ws/"progress")
            import buddy26
            buddy_receipt = buddy26.check(ref, ws / "progress", buddy)
            import setup_ram26
            ram_receipt = setup_ram26.check(ws / "progress", isolated,ram_trace)
        else:
            require(not (ws/"progress/metal-mount.json").exists(),"Metal mount repair requires explicit mode")
        if gpu_prepare:
            import gpu_prepare26
            require(metal_mount,"GPU preparation requires repaired mount")
            gpu_prepare26.check_kernel(base,ws/"progress")
            platform_receipt=k80.check_kernel(base,ws/"progress",k80_identity)
        else:
            require(not (ws/"progress/gpu-prepare.json").exists(),"GPU preparation needs explicit mode")
        if iphone_display:
            import iphone_display26
            require(ui_identity and gpu_prepare,'iPhone display requires the phone model profile')
            iphone_display26.check_kernel(base,ws/'progress')
        else:
            require(not (ws/'progress/iphone-display.json').exists(),'iPhone geometry needs explicit profile')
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
        desktop=ram_trace and not isolated
        if desktop:
            import desktop10
            require(cd==previous['components'],'Prior component set mismatch')
            cd=desktop10.check(original,cd)
            shutil.copyfile(original/'desktop10.json',checks/'desktop10.json')
        package26.verify_link(lab, original, g, cd)
        folder = tmp / "session"
        folder.mkdir(mode=0o700)
        adt = folder / "kernel.macho.adt"
        baseline = (lab / "bound-root/kernel.macho.adt").read_bytes()
        require(baseline == (r2 / "boot/kernel.macho.adt").read_bytes(), "R2 tree mismatch")
        props = verified_properties(ref, lab, baseline, network_identity=network_identity, ui_identity=ui_identity,k80_identity=k80_identity)
        if gpu_prepare:
            import gpu_prepare26
            make_tree,check_tree=gpu_prepare26.make_tree,gpu_prepare26.validate_tree
        else:
            make_tree,check_tree=trial_tree,validate_tree
        adt.write_bytes(make_tree(ref, g, props))
        check_tree(ref, adt.read_bytes(), baseline, sha(adt), props)
        other = make_tree(ref, g, props)
        a, b = [check_interrupts.nodes(x, ref)["/chosen"] for x in (adt.read_bytes(), other)]
        require(
            all(a[prop] != b[prop] for prop in ("random-seed", "houji,pac-entropy")),
            "Reused random inputs",
        )
        tc = folder / "kernel.macho.trustcache"
        if desktop:desktop10.cache(original,cd,tc)
        else:shutil.copyfile(r2 / "boot" / tc.name, tc)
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
            *("--kernel-arg=" + s for s in args.split()),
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
            no_timeout=no_timeout,gpu_prepare=gpu_prepare,surface_sync=surface_sync,isolated=isolated,ram_trace=ram_trace,
        )
        if revision in ("R5", "R6", "R7", "R8", "R9", "R10"):
            diagnostic = read(original / "linked/build-manifest.json")
            import entry26
            require(info["kernel"] == entry26.expected(previous["kernel"],diagnostic,original,revision,isolated),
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
            expected=cd if desktop and key=='components' else previous[key]
            require(info[key] == expected, "Trial identity drift: " + key)
        require(info["args"] == args, "Trial boot arguments drift")
        require(
            normal_boot_args(info["args"], no_timeout,gpu_prepare,surface_sync,isolated,ram_trace) == normal_boot_args(previous["args"]),
            "Trial baseline boot arguments drift",
        )
        require(
            info["fat_members"][tc.name] == (sha(tc) if desktop else previous["fat_members"][tc.name])
            and info["boot_sha256"] != previous["boot_sha256"],
            "Trust bundle or freshness",
        )
        info.update(
            trial_revision=revision,
            private_single_use=True,
            return_policy_seconds=8,
            loader_failure_hold_seconds=8,
            early_watchdog_seconds=[60, 65],
            kernel_trial_seconds=0 if no_timeout else 300,
            kernel_trial_timeout_disabled=no_timeout,
            efi_rng_provider="EDK II Arm RngDxe",
            boot_local_entropy=True,
            root_installed_on_device="verified before R2",
            recovery_prearmed_on_device="requires fresh check before trial",
        )
        if ram_trace:
            import ram_trace26 as rt
            info["ram_trace"] = rt.check(original)
            require(info["ram_trace"]["profile"] == rt.profile_name(isolated,k80_identity),"Window binding mismatch")
            if k80_identity:
                info["k80_identity"] = platform_receipt
                store(checks/"k80-identity.json",platform_receipt)
            store(checks/"ram-trace.json",info["ram_trace"])
            if not isolated:
                import resume_cow26
                info["populated_cow"]=resume_cow26.check(original)
                store(checks/"populated-cow.json",info["populated_cow"])
        if isolated:
            info.update(isolated_data=True,skip_setup=True,data_ramdisk_sha256=ram_receipt["data_seed"]["encoded_sha256"])
            store(checks / "isolated.json", ram_receipt)
        if buddy:
            info["buddy"] = buddy
            store(checks / "buddy.json", buddy_receipt)
        if migration_resume:
            info["migration_resume"] = True
            shutil.copyfile(original / "migration-resume.json", checks / "migration-resume.json")
        if touch_gpio:
            info["touch_gpio"] = True
            shutil.copyfile(original / "touch-gpio.json", checks / "touch-gpio.json")
        if gpu_prepare:
            info["gpu_prepare"] = True
            shutil.copyfile(original/"gpu-prepare.json",checks/"gpu-prepare.json")
        if surface_sync:
            info["surface_sync"] = True
        if iphone_display:
            info['iphone_display']=True
            shutil.copyfile(original/'iphone-display.json',checks/'iphone-display.json')
        if metal_mount:
            info["metal_mount"] = True
            shutil.copyfile(original/"metal-mount.json",checks/"metal-mount.json")
        if ui_identity:
            import ui_identity26

            info["ui_identity"] = ui_identity26.receipt(ref, lab)
            store(checks / "ui-identity.json", info["ui_identity"])
        if network_identity:
            import network_identity26

            info["network_identity"] = network_identity26.receipt(ref, g)
            store(checks / "network-identity.json", info["network_identity"])
        if revision in ("R6", "R7", "R8", "R9", "R10"):
            if no_timeout:
                shutil.copyfile(original / "no-timeout.json", checks / "no-timeout.json")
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
                "verified_additions": {k: sorted(set(m)-({"model","compatible"} if k=="/" else set())) for k,m in props.items()},
                "removed_identity_fields": platform_receipt["removed"] if k80_identity else {},
                "compatible_replacement": platform_receipt["compatible"] if k80_identity else None,
                "verified_replacements": {"/model": props['/']['model'].rstrip(b'\0').decode('ascii')} if ui_identity else {},
                "r2_properties_preserved_except_random_seed": not ui_identity,
                "hardware_and_storage_properties_preserved": True,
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
