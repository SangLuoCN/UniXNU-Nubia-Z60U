"""Local 23G90 host stages. No boot, flash, remote or physical-device entry point."""

import argparse
import json
import os
import runpy
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import board26
import common26
import data_seed
import firmware26 as fw
import geometry26
import inputs
import mac_root
import sources
import tree26

HERE = Path(__file__).resolve().parent


def save(path, obj):
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False) + "\n")


def verify_host(ref, lab, out, snapshots, uefi, *, data_dir=None):
    arch = lab / "uefi/Build/nx721jPkg/DEBUG_CLANGPDB"
    fw.publish(arch, uefi, out)
    pid = out / "pid1/init"
    fw.call("codesign", "--verify", "--strict", pid)
    fw.require(
        not subprocess.check_output(["xcrun", "nm", "-u", pid]).strip(), "Unresolved PID 1 symbols"
    )
    fw.require(
        fw.sha(pid) == json.loads((pid.parent / "pid1-receipt.json").read_text())["sha256"],
        "PID 1 digest",
    )
    tcache = out / "tc/original-static-23g90.bundle"
    fw.require(
        fw.sha(tcache) == "8fd4ebf72a1c7517f6f324feb45a665a49ec79be6c733ce1e01f6d27e2983a91",
        "Static module",
    )
    data = data_dir if data_dir is not None else out / "data"
    print("Checking Data artifacts:", data, flush=True)
    metadata = (data / "shngdata-init-33blocks.bin").read_bytes()
    data_seed.validate_metadata(ref, metadata)
    fw.require((data / "shngdata-header.bin").read_bytes() == metadata[:4096], "Data header")
    fw.require(
        fw.sha(data / "NX721J-23G90-Data-seed.hfsx")
        == "b40a70d40bb06248ff015450227be413263ee4474df6e8dcb50abf9b7cac2df1",
        "Data seed",
    )
    geom = geometry26.geometry(ref, snapshots)
    inc = out / "geometry"
    geometry26.gpt_headers(inc, geom)
    save(inc / "layout-only.json", geom)
    fw.require(not geom["root_bound"] and "root_image_sha256" not in geom, "Borrowed root identity")
    fw.require(
        geom["log_relative_lba"] * 4096 < 16633561088 < geom["root_relative_byte_start"],
        "Retained 24A446 extent changed",
    )
    adt = tree26.board_tree(ref)
    import platform26

    platform26.test_selection(ref, adt)
    path = lab / "board-only.adt"
    path.write_bytes(adt)
    with tempfile.TemporaryDirectory(dir=lab) as scratch:
        tmp = Path(scratch)
        drv = lab / "core/drivers/DarwinBoot/DarwinBootPkg/Driver"
        fw.call(
            "xcrun",
            "--sdk",
            "macosx",
            "clang",
            "-O2",
            "-I",
            drv,
            HERE / "test_loader26.c",
            "-o",
            tmp / "loader",
        )
        fw.call(tmp / "loader", path, tcache)
        truncated = tmp / "truncated"
        truncated.write_bytes(adt[:-1])
        fw.require(
            subprocess.run([tmp / "loader", truncated, tcache], check=False).returncode == 2,
            "Truncated ADT accepted",
        )
        truncated.write_bytes(tcache.read_bytes()[:-1])
        fw.require(
            subprocess.run([tmp / "loader", path, truncated], check=False).returncode == 3,
            "Truncated trust cache accepted",
        )
        (tmp / "libkern").mkdir()
        shutil.copyfile(lab / "kernel/xnu-src/libkern/libkern/crc.h", tmp / "libkern/crc.h")
        fw.call(
            "xcrun",
            "--sdk",
            "macosx",
            "clang++",
            "-std=c++17",
            "-Wall",
            "-Werror",
            "-DZORN_UNIXNU64=1",
            "-DZORN_DATA_8G=1",
            "-I",
            tmp,
            "-I",
            inc,
            "-I",
            ref / "native/ios26/board/unit_hdrs/1233-ZornUfsCore26",
            HERE / "test_layout26.cpp",
            "-lz",
            "-o",
            tmp / "layout",
        )
        fw.call(tmp / "layout", snapshots / "primary.observed", snapshots / "backup.observed")
        fw.call(
            "xcrun",
            "--sdk",
            "macosx",
            "clang++",
            "-std=c++17",
            "-Wall",
            "-Wextra",
            "-Werror",
            "-fsanitize=address,undefined",
            "-iquote",
            ref / "native/ios26/board/include",
            "-iquote",
            ref / "native/ios26-ft313",
            HERE / "test_goodix26.cpp",
            "-o",
            tmp / "berlin",
        )
        fw.call(tmp / "berlin")
        test_binding(ref, lab, tmp, geom)
        import host_tests26

        host_tests26.readback(tmp)
        host_tests26.shim_size(uefi)
        if (lab / "firmware/origin.json").exists():
            import target_assets26

            target_assets26.selftest(ref, lab, tmp)
        if (lab / "kernel/nx-geometry.json").exists():
            host_tests26.check_objects(lab)
    print("PASS host-only checks; no boot image or live device tested")


def test_binding(ref, lab, tmp, geom):
    # A synthetic fixture is used in temporary host tests only. No root or ADT is packaged.
    g = dict(
        geom,
        root_bound=True,
        root_image_sha256="12" * 32,
        root_hfs_volume_id_hex="34" * 8,
        root_volume_uuid="aaaaaaaa-bbbb-3ccc-8ddd-eeeeeeeeeeee",
    )
    path = tmp / "fixture.json"
    save(path, g)
    k = runpy.run_path(str(ref / "scripts/build-zorn-ios26-kernel.py"))
    inc, _ = k["generate_device_geometry_headers"](tmp, path)
    geometry26.gpt_headers(tmp / "nx", geom)
    for name in ("ZornUnixnu64.h", "ZornPlatformGptPins26.h"):
        fw.require(
            (inc / name).read_bytes() == (tmp / "nx" / name).read_bytes(), "GPT template drift: " + name
        )
    header = (inc / "ZornRootWindow26.h").read_text()
    adt = tree26.board_tree(ref, g)
    fixed = tree26.board_compatible(header)
    tree26.verify(ref, adt, fixed)
    import root26

    root26.write_geometry(g, tmp / "nx")
    actual = (tmp / "nx/ZornRootWindow26.h").read_text()
    tree26.verify(ref, adt, actual)
    cpp = tmp / "window.cpp"
    cpp.write_text("""#include "ZornHfsImage26.h"
#include <cassert>
int main() {
    using namespace ZornHfsImage26;
    static_assert(sizeof(ZornRootWindow26::ImageSha256)==32);
    assert(window(0,Start,Bytes) && !window(1,Start,Bytes) && !window(0,Start+4096,Bytes));
    unsigned char vh[4096]{};
    vh[1024]='H';vh[1025]='X';vh[1027]=5;
    vh[1066]=0x10;vh[1069]=0x80;
    for (unsigned i=0;i<8;++i) vh[1128+i]=0x34;
    assert(header(vh,sizeof(vh)));
    assert(!header(vh,1135));
    vh[1128]^=1;
    assert(!header(vh,sizeof(vh)));
}
""")
    fw.call(
        "xcrun",
        "--sdk",
        "macosx",
        "clang++",
        "-std=c++17",
        "-Wall",
        "-Wextra",
        "-Werror",
        "-I",
        tmp / "nx",
        cpp,
        "-o",
        tmp / "window",
    )
    fw.call(tmp / "window")
    print(
        "PASS K80 and actual NX721J headers agree with ADT, compiled C++ HFSX bounds and identity checks"
    )

    for case, bad in [
        ("K80 identity", header),
        ("wrong digest", actual.replace("0x12,0x12", "0x11,0x12", 1)),
        ("wrong window", actual.replace("WindowBytes[] = {0x0,", "WindowBytes[] = {0x1,", 1)),
    ]:
        try:
            tree26.verify(ref, adt, bad)
        except ValueError:
            continue
        raise ValueError("Accepted " + case)
    try:
        tree26.board_tree(ref, geom)
    except ValueError:
        pass
    else:
        raise ValueError("Missing root was accepted")
    print("PASS synthetic root/header, identity, missing digest, wrong digest and window negatives")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "stage",
        choices=[
            "inputs",
            "firmware",
            "install",
            "data",
            "common",
            "board",
            "oem-xnu",
            "audio",
            "libraries",
            "supplicant",
            "metal",
            "wifi",
            "iris",
            "link-audit",
            "package",
            "audit-root",
            "audit-release",
            "trial",
            "audit-trial",
            "native-preflight",
            "native-integration",
            "native-target",
            "link",
            "verify-root",
            "sign-root",
            "test-policy",
            "test",
            "root",
        ],
    )
    p.add_argument("--workspace", type=Path, default=HERE.parents[2])
    p.add_argument("--trial-revision", choices=["R3", "R4", "R5", "R6", "R7", "R8", "R9", "R10"], default="R3")
    p.add_argument("--lab", type=Path)
    p.add_argument("--output", type=Path)
    p.add_argument(
        "--data-dir", type=Path,
        help="Separate Data artifact directory to verify in test/root (default: OUTPUT/data)",
    )
    p.add_argument("--firmware-work", type=Path, help="Private trial firmware workspace")
    p.add_argument("--ipsw", type=Path, default=Path.home() / "Downloads" / inputs.NAME)
    p.add_argument("--external-build", action="store_true",
                   help="Use an attached APFS build volume at .local-build/nx26/r11/volume")
    p.add_argument("--volumes", type=Path)
    p.add_argument(
        "--resume-os",
        type=Path,
        help="Resume a completed local OS copy with only a missing zero-length .file",
    )
    p.add_argument("--owner-key", type=Path, help="Path to the local project signing key")
    p.add_argument("--owner-public", type=Path, help="Independent project public key (PEM)")
    p.add_argument("--generation", type=int)
    p.add_argument("--receipt", type=Path)
    p.add_argument(
        "--trusted-key", type=Path, help="Previously trusted public anchor, independent of receipt"
    )
    a = p.parse_args()
    base = a.workspace.resolve()
    if a.data_dir is not None:
        if a.stage not in ("test", "root"):
            p.error("--data-dir requires test or root")
        a.data_dir = a.data_dir.resolve()
    if a.external_build and a.stage != "native-target":
        p.error("--external-build requires native-target")
    if a.stage == "native-target":
        import native_target26
        native_target26.run(base, a.ipsw, external=a.external_build)
        return
    if a.stage == "native-integration":
        import integration26

        integration26.run(base)
        print("Host evidence only. Original component integration remains incomplete.")
        return
    if a.stage == "native-preflight":
        import security26

        security26.run(base, base / ".local-build/nx26/r10", base / "Z60U-output/NX721J-23G90-R10-host")
        return
    if a.stage in ("trial", "audit-trial"):
        # Do not create the destination before the private builder can publish atomically.
        import audit_trial26
        import trial26

        fw.require(a.lab is None, "Use --firmware-work for the trial firmware")
        rev = a.trial_revision
        target = (a.output or base / f"Z60U-output/NX721J-23G90-{rev}").resolve()
        ws = (a.firmware_work or base / f".local-build/nx26/{rev.lower()}/final").resolve()
        if a.stage == "trial":
            trial26.build(base, ws, target, True, rev)
        print(json.dumps(audit_trial26.audit(base, ws, target, rev), indent=2))
        return
    lab = (a.lab or base / ".local-build/nx26").resolve()
    out = (a.output or base / "Z60U-output/NX721J-iOS26.6.2").resolve()
    cache = base / "references/UniXNU-Nubia-Z60U/out/nx721j-23g90/sources"
    ref = base / "references/UniXNU-zorn"
    uefi = base / "references/UEFI-Nubia-Z60U"
    snapshots = base / "inputs/NX721J-R28-install"
    core = lab / "UniXNU"
    for folder in (lab, out):
        fw.require(not str(folder).startswith("/dev/"), "Host workspace only")
        folder.mkdir(exist_ok=True, parents=True)
    fw.require(fw.revision(ref) == sources.K80, "Wrong K80 main revision")
    fw.call("git", "-C", ref, "diff", "--quiet", "HEAD", "--")
    install = runpy.run_path(str(ref / "scripts/prepare-zorn-ios26-install.py"))
    if a.stage == "inputs":
        inputs.stage(a.ipsw, lab, verify_archives_only=True)
        fw.call(
            sys.executable,
            ref / "scripts/prepare-zorn-trustcache.py",
            "--ios26",
            "--ipsw",
            a.ipsw,
            "--output",
            out / "tc",
        )
    elif a.stage == "firmware":
        fw.publish(fw.firmware(lab, ref, uefi, core), uefi, out)
    elif a.stage == "install":
        pins = json.loads(
            (ref / "profiles/os" / sources.PROFILE / "from-scratch-upstreams.json").read_text()
        )["upstreams"]
        sources.fetch(cache, pins, ("hakios",))
        fw.require(not (cache / "hakios-reference").exists(), "Unexpected PID 1 source override")
        import pid26

        pid26.build(install, cache, out)
        data_seed.build(install, out)
    elif a.stage == "data":
        data_seed.build(install, out)
    elif a.stage == "common":
        common26.common(ref, core, cache, lab / "kernel")
        common26.reference_headers(ref, lab)
        report = common26.check_objects(ref, cache, lab / "kernel")
        fw.require(
            all(report["objects"].values())
            and not any("error:" in e and "linker command failed" not in e for e in report["errors"]),
            "XNU compilation errors",
        )
        if report["make_exit"]:
            fw.require(any("Undefined symbols" in e for e in report["errors"]), "Unexpected make error")
            print("Reference object stage only. External symbols still unresolved.")
    elif a.stage == "test-policy":
        import owner26

        owner26.regression(ref, lab)
    elif a.stage == "sign-root":
        import owner26

        fw.require(
            a.owner_key and a.owner_public and a.generation, "Owner key pair and generation required"
        )
        print(
            owner26.make_receipt(
                ref,
                lab,
                out / "root/ios26-root.hfsx",
                snapshots,
                a.owner_key,
                a.owner_public,
                a.generation,
            )
        )
    elif a.stage == "verify-root":
        import root26

        fw.require(
            a.receipt and a.trusted_key, "A signed receipt and independent public key are required"
        )
        root26.verify_policy(ref, lab, out / "root/ios26-root.hfsx", snapshots, a.receipt, a.trusted_key)
    elif a.stage == "oem-xnu":
        import target_assets26

        target_assets26.xnu_headers(ref, lab)
        result = common26.check_objects(ref, cache, lab / "kernel")
        fw.require(
            all(result["objects"].values())
            and not any("error:" in x and "linker command failed" not in x for x in result["errors"]),
            "XNU object failure",
        )
        if result["make_exit"]:
            fw.require(any("Undefined symbols" in e for e in result["errors"]), "Unexpected make failure")
            print("XNU objects only. Use link-audit to check the external driver link.")
    elif a.stage == "board":
        root = out / "root/ios26-root.hfsx"
        board26.compile_board(ref, cache, lab, snapshots, root=root if root.exists() else None)
    elif a.stage == "wifi":
        import wireless26

        wireless26.build(ref, lab)
    elif a.stage in ("metal", "iris"):
        import components26

        components26.rebuild(a.stage, lab, cache)
    elif a.stage == "libraries":
        common26.verified_libs(ref, lab)
    elif a.stage == "supplicant":
        import wifi26

        wifi26.supplicant(ref, lab)
    elif a.stage == "audit-root":
        import audit26

        audit26.inspect_root(lab, out)
    elif a.stage == "audit-release":
        import release26

        release26.run(ref, lab, uefi, out, snapshots, a.trusted_key)
    elif a.stage == "package":
        import package26

        package26.build(ref, lab, uefi, out, snapshots)
    elif a.stage == "link":
        common26.link_audit(ref, lab, output=out, snapshots=snapshots)
    elif a.stage == "link-audit":
        common26.link_audit(ref, lab)
    elif a.stage == "audio":
        fw.require(fw.sha(a.ipsw) == inputs.LOCK["sha256"], "IPSW checksum mismatch")
        common26.media(lab / "UniXNU-zorn", lab, cache, a.ipsw)
    elif a.stage == "test":
        verify_host(ref, lab, out, snapshots, uefi, data_dir=a.data_dir)
    elif a.stage == "root":
        folder = a.volumes or lab / "ipsw-volumes"
        osvol, sysvol = [
            folder / inputs.LOCK["components"][name]["member"].removesuffix(".aea")
            for name in ("OS", "Cryptex1,SystemOS")
        ]
        missing = [f.name for f in (osvol, sysvol) if not f.is_file()]
        fw.require(not missing, "Missing authorized mountable 23G90 inputs: " + ", ".join(missing))
        app = inputs.LOCK["components"]["Cryptex1,AppOS"]
        appvol = lab / "ipsw-volumes" / app["member"]
        fw.require(fw.sha(appvol) == app["sha256"], "AppOS checksum")
        verify_host(ref, lab, out, snapshots, uefi, data_dir=a.data_dir)
        md = mac_root.compose(install, out, osvol, sysvol, appvol, out / "pid1/init", a.resume_os)
        tree26.bind(ref, snapshots, Path(md["root_image"]), lab / "bound-root")


if __name__ == "__main__":
    os.umask(0o077)
    main()
