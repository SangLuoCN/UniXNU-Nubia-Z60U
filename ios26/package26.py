"""Package the local NX721J 23G90 kernel, verified disk identity and embedded UEFI."""

import json
import re
import runpy
import shutil
import struct
import subprocess
import sys
import tempfile
import tomllib
import zlib
from pathlib import Path

import ci_report
import firmware26 as fw
import link26
import root26
import sources
import tree26
from firmware26 import call, require, sha

HERE = Path(__file__).resolve().parent
# The trial selector is for an installation with recovery pre-armed by the
# external operator. No host command below sets up recovery or writes a device.
# Keep the launchd cache development switch aligned with K80's iOS 26 resume
# diagnostic; the host-side root audit still verifies the stock cache and its
# detached signature.
ARGS = (
    "rootdev=md0 -v launchdsuffix=release zorn_wdt=1 zorn26_prearmed_recovery=1 "
    "zorn26_trial_seconds=300 zorn26_cpu_presenter=1 zorn26_software_accelerator=2 "
    "sample=0 zorn26_data_write=1 native-ufs-target=nx721j native-ufs-probe=2 "
    "launchd_unsecure_cache=1"
)
STATIC = "8fd4ebf72a1c7517f6f324feb45a665a49ec79be6c733ce1e01f6d27e2983a91"


SURFACE_SYNC_ARG = "exec_env=backboardd:CA_DISABLE_ASYNCHRONOUS=1"


def boot_args(no_timeout=False, gpu_prepare=False, surface_sync=False, isolated=False, ram_trace=False):
    args = ARGS.replace("zorn26_trial_seconds=300", "zorn26_trial_seconds=0") if no_timeout else ARGS
    if ram_trace:
        from ram_trace26 import FLAG
        import p0_26
        require(no_timeout and gpu_prepare and surface_sync==(isolated or not p0_26.snapshot()),"Invalid trace boot arguments")
        args += " "+FLAG
        if not isolated:
            from resume_cow26 import ARG
            args=args.replace("zorn26_data_write=1",ARG)
    if isolated:
        from setup_ram26 import SELECTOR
        args = args.replace("zorn26_data_write=1", SELECTOR)
    args += " nx721j-gpu-prepare=1 zorn26_owned_clocks=1" if gpu_prepare else ""
    args += " " + SURFACE_SYNC_ARG if surface_sync else ""
    if ram_trace and not isolated:
        import p0_26
        if p0_26.arguments():
            args += " " + " ".join(p0_26.arguments())
            p0_26.strip_verified(args)
    return args


def get_hashes(lab, out, tmp):
    values = link26.retain_receipts(lab / "kernel", tmp)
    pid = out / "pid1/init"
    call("codesign", "--verify", "--strict", pid)
    details = subprocess.check_output(
        ["codesign", "--display", "--verbose=4", pid], stderr=subprocess.STDOUT, text=True
    )
    (pid_hash,) = re.findall(r"^CDHash=([0-9a-f]{40})$", details, re.MULTILINE)
    receipt = json.loads((pid.parent / "pid1-receipt.json").read_text())
    require(
        pid_hash == receipt["cdhash"]
        and sha(pid) == receipt["sha256"]
        and receipt["resource_base"] == "/redwood",
        "Invalid PID 1 receipt",
    )
    values["pid1"] = pid_hash
    require(len(values) == len(set(values.values())) == 5, "Missing or duplicate component identity")
    return values


def check_cache(k, out, path, cd):
    original = out / "tc/original-static-23g90.bundle"
    require(sha(original) == STATIC, "Static trust module changed")
    tc = k["validate_trustcache_bundle"](path, list(cd.values()))
    blob = path.read_bytes()
    count, first, second = struct.unpack_from("<III", blob)
    require(
        count == 2
        and first == 12
        and blob[first:second] == original.read_bytes()[8:]
        and tc["entries"] == [3584, 5],
        "Original static module or engineering module mismatch",
    )
    return tc


def verify_link(lab, out, g, cd):
    folder = out / "linked"
    kernel = folder / "kernel.macho"
    meta = json.loads((folder / "build-manifest.json").read_text())
    raw = kernel.read_bytes()
    info = ci_report.inspect(raw)
    require(
        meta["profile"] == sources.PROFILE
        and meta["root_sha256"] == g["root_image_sha256"]
        and meta["root_uuid"] == g["root_volume_uuid"]
        and meta["kernel_sha256"] == info["sha256"]
        and info["undefined"] == 0
        and info["pac_config"]
        and info["pac_keys_section"],
        "Bad kernel or stale binding",
    )
    require(
        meta["trust_cdhashes"] == {n: v for n, v in cd.items() if n != "pid1"}, "Kernel component changed"
    )
    policy = lab / "bound-root/owner-policy"
    rec = json.loads((policy / "receipt.json").read_text())
    require(g["root_image_sha256"] == rec["root_sha256"], "Stale owner manifest")
    for name, want in [
        ("manifest.bin", rec["manifest"]["sha256"]),
        ("owner-public.bin", rec["anchor"]["sha256"]),
        ("verified-root-read-table.bin", rec["table_sha256"]),
    ]:
        p = policy / name
        require(sha(p) == want and raw.count(p.read_bytes()) == 1, "Kernel binding mismatch: " + name)
    require(
        b"houji_native_root=1 zorn26_root=1 zorn26_installed_root_trial=1" in raw,
        "Missing K80 root defaults",
    )
    require(
        not subprocess.check_output(["xcrun", "nm", "-u", kernel]).strip(), "Remaining undefined symbols"
    )
    return info


def check_boot(ref, lab, uefi, out, folder, g, cd, tmp, *, firmware=None, trial=None, no_timeout=False, gpu_prepare=False, surface_sync=False, isolated=False, ram_trace=False):
    k = runpy.run_path(str(ref / "scripts/package-zorn-ios26-boot.py"))
    nx = runpy.run_path(str(uefi / "scripts/nx721j_embedded.py"))
    boot = folder / "boot.img"
    image = boot.read_bytes()
    report = nx["inspect"](image)
    require(report["hardware_tested"] is False, "Unexpected hardware receipt")
    header = nx["board_header"]()
    require(image[:8] == header[:8] and image[12:4096] == header[12:], "Unexpected Android header")
    compressed = struct.unpack_from("<I", image, 8)[0]
    blob = zlib.decompress(image[4096 : 4096 + compressed], 31)
    fd = ((firmware or out / "firmware") / "SILICIUM_UEFI.fd").read_bytes()
    require(
        blob[4096 : 4096 + len(fd)] == fd and report["appended_dtb_sha256"] is None,
        "Embedded FD mismatch",
    )
    fat = tmp / "readback.img"
    fat.write_bytes(blob[4096 + len(fd) :])
    require(fat.stat().st_size == 192 << 20 and sha(fat) == sha(folder / "payload.img"), "FAT readback")
    nx["check_menu"](fat)
    validate = k["verify_edk2_fat32"]
    validate.__globals__["FAT_LABEL"] = b"NX721J     "
    report["fat32"] = validate(fat.read_bytes())
    with fat.open("rb") as disk:
        primary = disk.read(512)
        disk.seek(512 * struct.unpack_from("<H", primary, 50)[0])
        backup = disk.read(512)
        require(primary == backup and not any(primary[446:510]), "FAT backup/MBR mismatch")
    call("/sbin/fsck_msdos", "-n", fat)

    menu = tomllib.loads(nx["read_payload_file"](fat, "unixnu.toml").decode())
    (entry,) = menu["entry"]
    require(
        entry["args"] == boot_args(no_timeout,gpu_prepare,surface_sync,isolated,ram_trace)
        and entry["path"] == "Payloads/kernel.macho"
        and "initrd" not in entry
        and not menu.get("driver")
        and menu["kits"]["autoload"] is False,
        "Unexpected boot menu",
    )
    files = {
        "kernel.macho": out / "linked/kernel.macho",
        "kernel.macho.adt": folder / "kernel.macho.adt",
        "kernel.macho.trustcache": folder / "kernel.macho.trustcache",
    }
    for name, source in files.items():
        item = nx["read_payload_file"](fat, "Payloads/" + name)
        require(item == source.read_bytes(), "FAT file mismatch: " + name)
        (tmp / name).write_bytes(item)
    adt = tmp / "kernel.macho.adt"
    tc = tmp / "kernel.macho.trustcache"
    reference = lab / "bound-root/kernel.macho.adt"
    if trial is None:
        require(sha(adt) == sha(reference), "Stale device tree")
    else:
        from trial26 import validate_menu, validate_tree

        validate_menu(menu, primary, backup, trial.get("revision", "R3"), no_timeout,gpu_prepare,surface_sync,isolated,ram_trace)
        if gpu_prepare:
            from gpu_prepare26 import validate_tree as check_tree
        else:
            check_tree=validate_tree
        check_tree(ref, adt.read_bytes(), reference.read_bytes(), trial["adt_digest"], trial["props"])
    header=(lab / "kernel/nx-headers/ZornRootWindow26.h").read_text()
    if gpu_prepare:
        require(trial is not None,"GPU preparation requires explicit trial")
        from gpu_prepare26 import verify_tree
        verify_tree(ref,adt.read_bytes(),header,trial["props"])
    else:
        tree26.verify(ref,adt.read_bytes(),header)
    receipt = check_cache(k, out, tc, cd)
    drv = (lab / "core" if trial is None else trial["core"]) / "drivers/DarwinBoot/DarwinBootPkg/Driver"
    call(
        "xcrun",
        "--sdk",
        "macosx",
        "clang",
        "-O2",
        "-I",
        drv,
        HERE / "test_loader26.c",
        "-o",
        tmp / "parse",
    )
    call(tmp / "parse", adt, tc, tmp / "kernel.macho")
    broken = tmp / "bad"
    for index, content in enumerate((adt.read_bytes()[:-1], tc.read_bytes()[:-1], b"bad kernel")):
        broken.write_bytes(content)
        args = [adt, tc, tmp / "kernel.macho"]
        args[index] = broken
        require(
            subprocess.run([tmp / "parse", *args], check=False).returncode == index + 2,
            "Invalid input accepted",
        )
    report.update(
        kernel=verify_link(lab, out, g, cd),
        components=cd,
        trust=receipt,
        fat_members={n: sha(p) for n, p in files.items()},
        args=boot_args(no_timeout,gpu_prepare,surface_sync,isolated,ram_trace),
        boot_sha256=sha(boot),
        boot_bytes=len(image),
        root_sha256=g["root_image_sha256"],
        root_uuid=g["root_volume_uuid"],
        host_only=True,
        device_tested=False,
        recovery_prearmed_on_device="not verified",
        root_installed_on_device="not verified",
    )
    return report


def build(ref, lab, uefi, out, snapshots):
    require(
        fw.revision(ref) == sources.K80
        and fw.revision(uefi) == fw.UEFI_PIN
        and fw.revision(lab / "UniXNU") == fw.CORE_PIN,
        "Revision mismatch",
    )
    g = link26.current_inputs(ref, lab, out, snapshots)
    require(root26.bound_data(lab, g), "No bound policy")
    k = runpy.run_path(str(ref / "scripts/package-zorn-ios26-boot.py"))
    nx = runpy.run_path(str(uefi / "scripts/nx721j_embedded.py"))
    target = out / "boot"
    require(not target.exists(), "Refusing to replace boot artifacts")
    with tempfile.TemporaryDirectory(dir=out) as scratch:
        tmp = Path(scratch)
        release = tmp / "boot"
        release.mkdir()
        cd = get_hashes(lab, out, tmp)
        verify_link(lab, out, g, cd)
        adt = release / "kernel.macho.adt"
        shutil.copyfile(lab / "bound-root/kernel.macho.adt", adt)
        tc = release / "kernel.macho.trustcache"
        call(
            sys.executable,
            "-B",
            lab / "UniXNU/scripts/trust-append-module.py",
            out / "tc/original-static-23g90.bundle",
            tc,
            *cd.values(),
        )
        check_cache(k, out, tc, cd)
        fat = release / "payload.img"
        call(
            sys.executable,
            "-B",
            HERE.parent / "scripts/build-nx721j-payload.py",
            "--kernel",
            out / "linked/kernel.macho",
            "--adt",
            adt,
            "--trust-cache",
            tc,
            "--output",
            fat,
            "--edk2-23g90",
            "--size-mib",
            "192",
            "--timeout",
            "0",
            "--title",
            "NX721J iOS 26.6.2 23G90",
            *("--kernel-arg=" + s for s in ARGS.split()),
        )
        receipt = release / "payload.img.json"
        receipt.write_text(receipt.read_text().replace(str(release), str(target)))
        nx["package"](out / "firmware/SILICIUM_UEFI.fd", fat, None, None, release / "boot.img")
        report = check_boot(ref, lab, uefi, out, release, g, cd, tmp)
        (release / "verified.json").write_text(json.dumps(report, indent=2) + "\n")
        release.rename(target)
        print("Verified host package", report["boot_sha256"])
