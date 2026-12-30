"""Offline verification of a private trial image against its deployed root and V3 format."""

import argparse
import hashlib
import json
import os
import runpy
import struct
import tempfile
import tomllib
import zlib
from pathlib import Path

import package26
import tree26
from firmware26 import require, sha
from trial26 import (
    firmware_check,
    normal_boot_args,
    read,
    validate_menu,
    validate_tree,
    verified_properties,
)


def audit(base, ws, dest, revision="R3", no_timeout=False, network_identity=False, migration_resume=False, ui_identity=False, touch_gpio=False, metal_mount=False, gpu_prepare=False, surface_sync=False, iphone_display=False, buddy=None, isolated=False, ram_trace=False, k80_identity=False):
    mtools=base/".local-build/mtools-4.0.49"
    if (mtools/"mtype").is_file():
        os.environ["PATH"]=str(mtools)+os.pathsep+os.environ.get("PATH","")
    target = dest / "boot/boot.img"
    require(
        target.is_file()
        and not target.is_symlink()
        and target.stat().st_nlink == 1
        and not target.stat().st_mode & 0o077,
        "Private single-use boot file required",
    )
    require(
        not any(p.suffix in [".adt", ".bin"] or p.name == "payload.img" for p in dest.rglob("*")),
        "Private raw material left in output",
    )
    lab = base / ".local-build/nx26"
    ref = base / "references/UniXNU-zorn"
    fw = base / "references/UEFI-Nubia-Z60U"
    archive = base / "Z60U-output"
    original = archive / "NX721J-iOS26.6.2"
    old = archive / "NX721J-23G90-R2"
    current = read(dest / "boot/verified.json")
    import k80_identity26 as k80
    require(("k80_identity" in current)==k80_identity and
            (dest/"checks/k80-identity.json").exists()==k80_identity and
            (not k80_identity or (ram_trace and ui_identity and iphone_display and gpu_prepare)),
            "K80 profile selection mismatch")
    import p0_26
    require(("ram_trace" in current)==ram_trace and (not ram_trace or
            ((isolated or (k80_identity and not buddy and revision=="R10" and metal_mount)) and no_timeout and surface_sync==(isolated or not p0_26.snapshot()))), "Wrong RAM trace profile")
    cow=ram_trace and not isolated
    require(("populated_cow" in current)==cow and (dest/"checks/populated-cow.json").exists()==cow,
            "Unexpected COW receipt")
    require((dest/"checks/ram-trace.json").exists()==ram_trace, "Unexpected RAM trace receipt")
    require(current.get("isolated_data",False)==isolated and (not isolated or
            (not buddy and revision=="R10" and migration_resume and metal_mount and iphone_display and gpu_prepare)),
            "Isolated Data selection mismatch")
    require(current.get("buddy") == buddy and (not buddy or
            (revision == "R10" and iphone_display and metal_mount)), "Wrong Buddy profile")
    require((dest / "checks/buddy.json").exists() == bool(buddy), "Unexpected Buddy receipt")
    require(current.get("migration_resume", False) == migration_resume, "Migration mode mismatch")
    require(("ui_identity" in current) == ui_identity, "UI identity mode mismatch")
    require(current.get("touch_gpio", False) == touch_gpio, "Touch runtime mode mismatch")
    require(current.get("metal_mount",False)==metal_mount,"Metal mount mode mismatch")
    require(current.get("gpu_prepare",False)==gpu_prepare,"GPU preparation mode mismatch")
    require(current.get("surface_sync",False)==surface_sync,"Surface sync mode mismatch")
    require(current.get('iphone_display',False)==iphone_display,'iPhone display mode mismatch')
    if iphone_display:
        import iphone_display26
        require(ui_identity and gpu_prepare,'iPhone display requires the phone model profile')
        require(read(dest/'checks/iphone-display.json')==iphone_display26.check_kernel(base,ws/'progress'),
                'iPhone display receipt mismatch')
    else:
        require(not (ws/'progress/iphone-display.json').exists(),'Unexpected iPhone display kernel')
    if surface_sync or p0_26.snapshot():
        import surface_sync26
        require(revision=="R10" and migration_resume and gpu_prepare,
                "Surface sync requires the measured CPU comparison profile")
        require(read(dest/"checks/surface-sync-proof.json")==
                surface_sync26.verify(base,ws/"progress/linked/kernel.macho"),
                "Surface policy differs from the original QuartzCore")
    if ui_identity:
        import ui_identity26

        require(ui_identity26.SYSTEM_MODEL!=b'iPhone18,1\0' or iphone_display,
                'iPhone 17 Pro identity requires the matching display profile')
        require(revision == "R10" and migration_resume and network_identity, "Wrong UI profile")
        expected_ui = ui_identity26.receipt(ref, lab)
        require(current["ui_identity"] == expected_ui == read(dest / "checks/ui-identity.json"),
                "UI identity receipt mismatch")
    require(("network_identity" in current) == network_identity, "Network handoff mode mismatch")
    if network_identity:
        import network_identity26

        expected_identity = network_identity26.receipt(ref, read(lab / "bound-root/device-geometry.json"))
        require(current["network_identity"] == expected_identity == read(dest / "checks/network-identity.json"),
                "Network identity receipt mismatch")
    require(current.get("kernel_trial_timeout_disabled", False) == no_timeout, "Timeout mode mismatch")
    require(current["kernel_trial_seconds"] == (0 if no_timeout else 300), "Timeout seconds mismatch")
    require(current.get("trial_revision", "R3") == revision, "Trial revision mismatch")
    previous = read(old / "boot/verified.json")
    if revision in ("R5", "R6", "R7", "R8", "R9", "R10"):
        if revision == "R10":
            import capture10 as progress26
            require(sha(dest / "checks/staging.json") ==
                    "4103b1f6f2d4c58445e20881529e81d120937175db8001b671859818a07c8b3c",
                    "R10 app catalog mismatch")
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
        diagnostic = ws / "progress"
        pin = progress26.check_kernel(diagnostic, original, lab, **({"ram_trace": True} if ram_trace else {}))
        if ram_trace:
            import ram_trace26 as rt
            require(current["ram_trace"]["profile"]==rt.profile_name(isolated,k80_identity),"Wrong trace region")
            require(rt.check(diagnostic)==current["ram_trace"]==read(dest/"checks/ram-trace.json"),
                    "RAM trace implementation changed")
        if migration_resume:
            import migration26

            migration26.check_kernel(base, diagnostic)
            require(read(dest / "checks/migration-resume.json") == read(diagnostic / "migration-resume.json"),
                    "Migration receipt mismatch")
        else:
            require(not (diagnostic / "migration-resume.json").exists(), "Unexpected migration kernel")
        if touch_gpio:
            import touch_gpio26

            require(ui_identity, "Touch runtime requires UI identity")
            touch_gpio26.check_kernel(base, diagnostic)
            require(read(dest / "checks/touch-gpio.json") == read(diagnostic / "touch-gpio.json"),
                    "Touch runtime receipt mismatch")
        else:
            require(not (diagnostic / "touch-gpio.json").exists(), "Unexpected touch runtime")
        if metal_mount:
            import metal_mount26
            metal_mount26.check_kernel(base,diagnostic)
            import buddy26
            receipt = buddy26.check(ref, diagnostic, buddy)
            import setup_ram26
            ram_receipt = setup_ram26.check(diagnostic,isolated,ram_trace)
            if cow:
                import resume_cow26
                require(resume_cow26.check(diagnostic)==current["populated_cow"]==read(dest/"checks/populated-cow.json"),
                        "COW identity mismatch")
            if isolated:
                require(ram_receipt==read(dest/"checks/isolated.json") and current["skip_setup"] is True and
                        current["data_ramdisk_sha256"]==ram_receipt["data_seed"]["encoded_sha256"],
                        "Isolated media receipt mismatch")
            if buddy:
                require(receipt == read(dest / "checks/buddy.json"), "Buddy receipt mismatch")
            require(read(dest/"checks/metal-mount.json")==read(diagnostic/"metal-mount.json"),"Metal mount receipt mismatch")
        else:
            require(not (diagnostic/"metal-mount.json").exists(),"Unexpected Metal mount repair")
        if gpu_prepare:
            import gpu_prepare26
            require(metal_mount,"GPU preparation needs repaired mount")
            gpu_prepare26.check_kernel(base,diagnostic)
            platform=k80.check_kernel(base,diagnostic,k80_identity)
            if k80_identity:
                require(platform==current["k80_identity"]==read(dest/"checks/k80-identity.json"),
                        "K80 platform consumer or receipt changed")
            require(read(dest/"checks/gpu-prepare.json")==read(diagnostic/"gpu-prepare.json"),"GPU preparation receipt mismatch")
        else:
            require(not (diagnostic/"gpu-prepare.json").exists(),"Unexpected GPU preparation")
        if no_timeout:
            import timeout26

            timeout26.check_kernel(ref, lab, diagnostic)
            require(read(dest / "checks/no-timeout.json") == read(diagnostic / "no-timeout.json"),
                    "Timeout receipt mismatch")
        else:
            require(not (diagnostic / "no-timeout.json").exists(), "Unexpected unlimited kernel")
        if revision in ("R6", "R7", "R8", "R9", "R10"):
            obj = read(diagnostic / "objects.json")
            require(current["trace"] == {key: obj[key] for key in
                    ("trial_id","relative_lba","absolute_lba","block_count","block_size","preflight")},
                    "Log geometry or trial ID mismatch")
        require(read(dest / "checks/objects.json") == read(diagnostic / "objects.json")
                and read(dest / "checks/kernel.json") == read(diagnostic / "linked/build-manifest.json"),
                "Stale diagnostic receipts")
        geometry = read(original / "geometry/device-geometry.json")
        with tempfile.TemporaryDirectory(dir=lab) as work:
            cd = package26.get_hashes(lab, original, Path(work))
            if cow:
                import desktop10
                require(cd==previous['components'] and read(dest/'checks/desktop10.json')==read(diagnostic/'desktop10.json'),'RAM10 baseline')
                cd=desktop10.check(diagnostic,cd)
                expected_cache=desktop10.cache(diagnostic,cd,Path(work)/'desktop.trustcache')
            checked = package26.verify_link(lab, diagnostic, geometry, cd)
        import entry26
        manifest = read(diagnostic / "linked/build-manifest.json")
        require(pin == checked["sha256"] and current["kernel"] == checked ==
                entry26.expected(previous["kernel"],manifest,diagnostic,revision,isolated),
                "Diagnostic kernel metadata")
        original = diagnostic
    deploy = read(archive / "NX721J-23G90-deploy/deployment.json")
    nx = runpy.run_path(str(fw / "scripts/nx721j_embedded.py"))
    image = target.read_bytes()
    require(
        sha(target) == current["boot_sha256"] != previous["boot_sha256"]
        and current["private_single_use"],
        "Wrong image",
    )
    check = runpy.run_path(str(base / ".local-build/nx-lan/v3/nximage.py"))["check"]
    result = check(target, current["boot_sha256"])
    layers = nx["inspect"](image)
    require(
        layers["image_sha256"] == result["sha256"] and layers["fat_crc32"] == result["fat_crc32"],
        "Bridge metadata mismatch",
    )
    raw = zlib.decompress(image[4096 : 4096 + struct.unpack_from("<I", image, 8)[0]], 31)
    require(raw[4096:0x301000] == (dest / "firmware/SILICIUM_UEFI.fd").read_bytes(), "Different FD")
    arch = ws / "uefi/Build/nx721jPkg/DEBUG_CLANGPDB"
    verify = firmware_check(arch, ws, ref, base / "references/uefi-zorn", nx, dest / "firmware")
    require(verify == read(dest / "checks/firmware.json"), "Firmware receipt")
    # Keep the decompressed 192 MiB payload alongside an externally stored
    # output rather than requiring free space on the system build volume.
    with tempfile.TemporaryDirectory(dir=dest.parent) as scratch:
        fat = Path(scratch) / "readback.img"
        fat.write_bytes(raw[0x301000:])
        require(sha(fat) == current["fat_sha256"] == layers["fat_sha256"], "FAT mismatch")
        primary = raw[0x301000:0x301200]
        start = 0x301000 + 512 * struct.unpack_from("<H", primary, 50)[0]
        backup = raw[start : start + 512]
        require(backup == primary, "FAT copies differ")
        menu = tomllib.loads(nx["read_payload_file"](fat, "unixnu.toml").decode("ascii"))
        validate_menu(menu, primary, backup, revision, no_timeout,gpu_prepare,surface_sync,isolated,ram_trace)
        require(
            "driver" not in menu and not menu["kits"]["autoload"] and "initrd" not in menu["entry"][0],
            "Unexpected driver or initrd",
        )
        files = {
            name: nx["read_payload_file"](fat, "Payloads/" + name) for name in current["fat_members"]
        }
        require(
            all(
                hashlib.sha256(blob).hexdigest() == current["fat_members"][name]
                for name, blob in files.items()
            ),
            "Files differ",
        )
        require(
            files["kernel.macho"] == (original / "linked/kernel.macho").read_bytes()
            and files["kernel.macho.trustcache"] == (expected_cache if cow else (old / "boot/kernel.macho.trustcache").read_bytes()),
            "Kernel or trust cache changed",
        )
        adt = files["kernel.macho.adt"]
        prior = (old / "boot/kernel.macho.adt").read_bytes()
        if gpu_prepare:
            from gpu_prepare26 import validate_tree as check_tree
        else:
            check_tree=validate_tree
        props=verified_properties(ref,lab,prior,network_identity=network_identity,ui_identity=ui_identity,k80_identity=k80_identity)
        check_tree(
            ref,
            adt,
            prior,
            current["fat_members"]["kernel.macho.adt"],
            props,
        )
        if gpu_prepare:
            from gpu_prepare26 import verify_tree
            nodes=verify_tree(ref,adt,(lab/"kernel/nx-headers/ZornRootWindow26.h").read_text(),props)
        else:
            nodes = tree26.verify(ref, adt, (lab / "kernel/nx-headers/ZornRootWindow26.h").read_text())
        ch = nodes["/chosen"]
        require(
            deploy["root_sha256"] == current["root_sha256"] == ch["zorn26,root-image-sha256"].hex()
            and deploy["root_volume_uuid"] == current["root_uuid"]
            and ch["darwinboot-memory-size"] == struct.pack("<Q", 8 << 30),
            "Bound root or DRAM mismatch",
        )
        require(
            current["args"] == package26.boot_args(no_timeout,gpu_prepare,surface_sync,isolated,ram_trace)
            and normal_boot_args(current["args"], no_timeout,gpu_prepare,surface_sync,isolated,ram_trace) == normal_boot_args(previous["args"])
            and current["trust"] == previous["trust"]
            and current["components"] == (cd if cow else previous["components"]),
            "Boot contract changed",
        )
        material = ch["houji,pac-entropy"]
        require(
            raw.count(material) == 1
            and all(
                material not in f.read_bytes() for f in dest.rglob("*") if f.is_file() and f != target
            ),
            "Unexpected copy of private trial material",
        )
    result.update(
        trial_revision=revision,
        firmware_only_checked_on_host=True,
        os_boot_confirmed=False,
        boot_request_sent=False,
        kernel_and_trust_equal_r2=revision in ("R3","R4"),
        trust_equal_r2=not cow,
        signed_desktop_component_checked=cow,
        diagnostic_kernel=revision in ("R5","R6","R7","R8","R9","R10"),
        verified_root_equal_deployment=True,
        full_boot_args_preserved=not no_timeout,
        session_timeout_disabled=no_timeout,
        network_identity_checked=network_identity,
        migration_resume_checked=migration_resume,
        ui_identity_checked=ui_identity,
        touch_gpio_checked=touch_gpio,
        metal_mount_checked=metal_mount,
        gpu_preparation_checked=gpu_prepare,
        surface_sync_checked=surface_sync or p0_26.snapshot(),
        forced_synchronous_ca=surface_sync,
        iphone_display_checked=iphone_display,
        buddy_profile_checked=buddy,
        isolated_data_checked=isolated,
        ram_trace_checked=ram_trace,
        populated_cow_checked=cow,
        k80_identity_checked=k80_identity,
        return_timeout=menu["boot"]["return_timeout"],
        independent_v3_readback=True,
    )
    return result


if __name__ == "__main__":
    os.umask(0o077)
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("--workspace", type=Path, default=Path(__file__).resolve().parents[3])
    a.add_argument("--firmware-work", type=Path, required=True)
    a.add_argument("--output", type=Path, required=True)
    a.add_argument("--trial-revision", choices=["R3", "R4", "R5", "R6", "R7", "R8", "R9", "R10"], default="R3")
    a.add_argument("--no-timeout", action="store_true")
    a.add_argument("--network-identity", action="store_true")
    a.add_argument("--migration-resume", action="store_true")
    a.add_argument("--ui-identity", action="store_true")
    a.add_argument("--touch-gpio", action="store_true")
    a.add_argument("--metal-mount", action="store_true")
    a.add_argument("--gpu-prepare", action="store_true")
    a.add_argument("--surface-sync", action="store_true")
    a.add_argument('--iphone-display',action='store_true')
    a.add_argument("--buddy", choices=["apply", "restore"])
    a.add_argument("--isolated",action="store_true")
    a.add_argument("--ram-trace",action="store_true")
    a.add_argument("--k80-identity",action="store_true")
    opts = a.parse_args()
    print(
        json.dumps(
            audit(opts.workspace.resolve(), opts.firmware_work.resolve(), opts.output.resolve(), opts.trial_revision,
                  no_timeout=opts.no_timeout, network_identity=opts.network_identity, migration_resume=opts.migration_resume, ui_identity=opts.ui_identity, touch_gpio=opts.touch_gpio, metal_mount=opts.metal_mount, gpu_prepare=opts.gpu_prepare, surface_sync=opts.surface_sync, iphone_display=opts.iphone_display, buddy=opts.buddy, isolated=opts.isolated,ram_trace=opts.ram_trace,k80_identity=opts.k80_identity), indent=2
        )
    )
