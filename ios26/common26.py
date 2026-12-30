"""Run the common K80 23G90 build stages in a clean, host-only tree."""

import json
import os
import runpy
from pathlib import Path

import sources
from firmware26 import CORE_PIN, require, revision


def common(ref, core, cache, dest, jobs=6):
    require(revision(ref) == sources.K80 and revision(core) == CORE_PIN, "Source pin mismatch")
    pins = json.loads(
        (ref / "profiles/os" / sources.PROFILE / "from-scratch-upstreams.json").read_text()
    )["upstreams"]
    up = sources.fetch(cache, pins)
    up["verified_root"] = core / "kits/VerifiedRoot"
    require(revision(up["verified_root"]) == pins["VerifiedRoot"]["commit"], "VerifiedRoot pin")
    k = runpy.run_path(str(ref / "scripts/build-zorn-ios26-kernel.py"))
    sdk = k["detect_sdk"](None)
    bison = k["detect_bison"](os.environ.get("HOST_BISON"))
    dest.mkdir(parents=True, exist_ok=False)
    env = os.environ.get("GIT_CEILING_DIRECTORIES")
    try:
        os.environ["GIT_CEILING_DIRECTORIES"] = str(dest.resolve())
        k["stage_prepare"](up, dest)
    finally:
        if env is None:
            os.environ.pop("GIT_CEILING_DIRECTORIES", None)
        else:
            os.environ["GIT_CEILING_DIRECTORIES"] = env
    hfs_headers(dest)
    import platform26

    platform26.prepare_xnu(dest)
    k["stage_support"](up, dest, sdk, bison, jobs)
    k["stage_storage"](up, dest, sdk, jobs)


def check_objects(ref, cache, dest, jobs=6):
    """Isolated reference compile. Never package or link these as a device build."""
    require(revision(ref) == sources.K80, "K80 pin mismatch")
    pins = json.loads(
        (ref / "profiles/os" / sources.PROFILE / "from-scratch-upstreams.json").read_text()
    )["upstreams"]
    up = sources.fetch(cache, pins)
    k = runpy.run_path(str(ref / "scripts/build-zorn-ios26-kernel.py"))
    sdk = k["detect_sdk"](None)
    bison = k["detect_bison"](os.environ.get("HOST_BISON"))
    args = k["make_xnu_args"](up, dest, sdk, bison, jobs)
    log = dest / "logs/reference-compile.log"
    rc = k["run"](
        [args[0], "-k", *args[1:]], env=k["make_common_env"](up, dest), log=log, check=False
    ).returncode
    obj = dest / "obj26/DEVELOPMENT_ARM64_ZORN"
    stats = {
        n: sum(p.suffix in (".o", ".cpo") for p in (obj / n).rglob("*"))
        for n in ("bsd", "osfmk", "iokit", "libkern", "security", "pexpert")
    }
    errors = [
        l[:300]
        for l in log.read_text(errors="replace").splitlines()
        if "error:" in l or "Undefined symbols" in l
    ]
    report = {
        "reference": sources.K80,
        "board": "ZORN",
        "objects": stats,
        "make_exit": rc,
        "errors": errors[:30],
        "bootable": False,
    }
    (dest / "reference-compile.json").write_text(json.dumps(report, indent=2) + "\n")
    print(report)
    return report


def hfs_headers(dest):
    # Upstream HFS declares the AKS interfaces even for builds that do not
    # compile them. Keep the include mandatory whenever CONFIG_PROTECT is on.
    h = dest / "xnu-src/bsd/sweet_hfs/core/hfs_iokit.h"
    text = h.read_text()
    include = "#include <AppleKeyStore/AppleKeyStoreFSServices.h>"
    start = "int hfs_unwrap_key("
    for anchor in (include, start, "__END_DECLS"):
        require(text.count(anchor) == 1, "Unexpected hfs-715 header")
    text = text.replace(include, "#if CONFIG_PROTECT\n" + include + "\n#endif")
    text = text.replace(start, "#if CONFIG_PROTECT\n" + start).replace(
        "__END_DECLS", "#endif\n\n__END_DECLS"
    )
    h.write_text(text)


def reference_headers(ref, lab):
    import linux26

    linux26.load(lab, ref)
    dest = lab / "kernel"
    k = runpy.run_path(str(ref / "scripts/build-zorn-ios26-kernel.py"))
    k["generate_audio_hal_header"](dest)
    import target_assets26

    target_assets26.xnu_headers(ref, lab)


def media(ref, lab, cache, ipsw):
    import subprocess
    import sys

    dest = lab / "kernel"
    require(revision(ref) == sources.K80 and revision(lab / "UniXNU") == CORE_PIN, "Wrong source")
    pins = json.loads(
        (ref / "profiles/os" / sources.PROFILE / "from-scratch-upstreams.json").read_text()
    )["upstreams"]
    up = sources.fetch(cache, pins)
    k = runpy.run_path(str(ref / "scripts/build-zorn-ios26-kernel.py"))
    sdk = k["detect_sdk"](None)
    c, cpp = k["write_synthetic_recipes"](up, dest, sdk)
    subprocess.run(
        [
            sys.executable,
            str(ref / "scripts/build-zorn-poster-init.py"),
            "--out",
            str(dest / "poster-init"),
        ],
        check=True,
    )
    k["stage_audio"](dest, lab / "UniXNU", sdk, c, cpp, ipsw)


def verified_libs(ref, lab):
    """Compile the unmodified libraries only. No policy generation without the root."""
    k = runpy.run_path(str(ref / "scripts/build-zorn-ios26-kernel.py"))
    kit = lab / "UniXNU/kits/VerifiedRoot"
    pins = json.loads(k["UPSTREAMS_FILE"].read_text())["upstreams"]
    require(
        revision(ref) == sources.K80 and revision(kit) == pins["VerifiedRoot"]["commit"], "Wrong revision"
    )
    mb = pins["mbedtls"]
    lib = sources.checkout(lab / "mbedtls-3.6.7", mb["url"], mb["commit"])
    ram = k["RAMBLOCK_PATCH_DIR"]
    target = lab / "kernel/verified-libraries"
    target.mkdir(exist_ok=True)
    cmd = [
        "xcrun",
        "--sdk",
        "iphoneos",
        "clang",
        "-target",
        "arm64e-apple-ios26.0",
        "-isysroot",
        str(k["detect_sdk"](None)),
        "-mkernel",
        "-ffreestanding",
        "-DKERNEL",
        "-std=gnu11",
        "-O2",
        "-fvisibility=hidden",
        "-Wno-sign-conversion",
        "-Wno-implicit-int-conversion",
        "-I",
        str(ram),
        "-I",
        str(kit / "include"),
        "-I",
        str(lib / "include"),
        "-I",
        str(lib / "library"),
        '-DMBEDTLS_CONFIG_FILE="ZornVerifiedRootCryptoConfig26.h"',
    ]
    src = [lib / "library" / (name + ".c") for name in k["MBEDTLS_SOURCES"]]
    src.extend([kit / "src/verified_root.c", ram / "ZornVerifiedRootCrypto26.c"])
    # Kernel snprintf has no user-space libSystem dependency.
    compat = target / "kernel-stdio"
    compat.mkdir(exist_ok=True)
    (compat / "stdio.h").write_text(
        "#pragma once\n#include <stddef.h>\n"
        "extern int snprintf(char *, size_t, const char *, ...) __attribute__((format(printf,3,4)));\n"
    )
    for item in src:
        includes = ["-I", str(compat)] if item.name == "oid.c" else []
        k["run"](
            cmd + includes + ["-c", str(item), "-o", str(target / (item.stem + ".o"))],
            log=target / (item.stem + ".log"),
        )
    print("PASS VerifiedRoot and mbedTLS library units", len(src))


def link_audit(ref, lab, *, output=None, snapshots=None, trace=None, capture=False, target_trust=None, no_timeout=False, migration_resume=False, touch_gpio=False, metal_mount=False, gpu_prepare=False, iphone_display=False, buddy=None, isolated_seed=None, ram_trace=False, k80_identity=False):
    """Invoke the reference linker in an isolated directory on existing objects."""
    require(not metal_mount or (migration_resume and touch_gpio and capture=="R10"),
            "Metal mount repair requires explicit R10 device integration")
    require(not gpu_prepare or metal_mount,"GPU preparation requires repaired plugin mount")
    require(not k80_identity or ram_trace,"K80 profile requires RAM2 trace")
    require(not ram_trace or ((isolated_seed or (k80_identity and not buddy and migration_resume and metal_mount)) and no_timeout), "RAM trace profile mismatch")
    require(not isolated_seed or (not buddy and iphone_display and capture=="R10"), "Conflicting Data profiles")
    require(not buddy or iphone_display, "Buddy profile requires the R10 phone display build")
    require(not iphone_display or gpu_prepare,"iPhone display requires the measured device profile")
    import tempfile

    require(revision(ref) == sources.K80, "Unexpected K80 source")
    require(target_trust is None or capture == "R10-host", "Native trust requires isolated link")
    k = runpy.run_path(str(ref / "scripts/build-zorn-ios26-kernel.py"))
    kernel = lab / "kernel"
    import link26

    if output is not None:
        geom = link26.current_inputs(ref, lab, output, snapshots)
    scratch_root = trace.resolve() if migration_resume else lab
    if migration_resume:
        require(no_timeout and capture == "R10" and trace is not None, "Migration mode needs explicit R10 unlimited build")
        require(trace.resolve().is_relative_to((lab / "r10-migration1").resolve()), "Migration build must stay in its isolated internal workspace")
    if target_trust is not None:
        require(trace is not None and trace.resolve().is_relative_to(lab.resolve() / "r11"),
                "expected private native link directory")
        scratch_root = trace.resolve()
    with tempfile.TemporaryDirectory(dir=scratch_root, prefix="partial-link-") as scratch:
        dest = Path(scratch)
        for group in (
            "obj26",
            "kernel-support",
            "board-objs",
            "storage-objs",
            "ath12k-wifi-objs",
            "qcom-iris-objs",
            "zorn-audio-objs",
            "poster-init",
            "native-metal-r3",
            "verified-root-policy",
        ):
            src = kernel / ("verified-libraries" if group == "verified-root-policy" else group)
            require(src.is_dir(), "Missing stage: " + group)
            import shutil

            target = dest / group
            if group == "obj26":
                import subprocess

                if migration_resume:
                    # Link only needs these regular XNU objects and three metadata files.
                    # Avoid copying generated headers and compiler intermediates to a nearly full disk.
                    objroot = src / "DEVELOPMENT_ARM64_ZORN"
                    required = [Path(p) for p in (objroot / "link.filelist").read_text().splitlines() if p.strip()]
                    required += [objroot / n for n in ("lastkerneldataconst.o", "lastkernelconstructor.o",
                                  "nonlto.o", "version.o", "all-alias.exp", "symbolsets.plist", "link.filelist")]
                    for item in set(required):
                        require(item.is_file() and not item.is_symlink() and item.resolve().is_relative_to(src.resolve()),
                                "Foreign XNU link input")
                        copied = target / item.resolve().relative_to(src.resolve())
                        copied.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copyfile(item, copied)
                else:
                    copy_options = "-cR" if src.stat().st_dev == dest.stat().st_dev else "-R"
                    subprocess.run(["cp", copy_options, str(src), str(target)], check=True)
                filelist = target / "DEVELOPMENT_ARM64_ZORN/link.filelist"
                paths = [Path(p) for p in filelist.read_text().splitlines() if p.strip()]
                local = [target / p.resolve().relative_to(src.resolve()) for p in paths]
                require(
                    all(p.resolve().is_relative_to(target) and p.is_file() for p in local),
                    "Foreign XNU input",
                )
                filelist.write_text("".join(str(p) + "\n" for p in local))
            else:
                target.mkdir()
                for item in src.iterdir():
                    if item.suffix in (".o", ".cpo", ".a") and item.is_file():
                        require(item.resolve().is_relative_to(src), "Foreign object")
                        if item.stat().st_size >= 64 << 20 and item.stat().st_dev == dest.stat().st_dev:
                            import subprocess

                            subprocess.run(["cp", "-c", str(item), str(target / item.name)], check=True)
                        else:
                            shutil.copyfile(item, target / item.name)
        import root26

        receipts = link26.retain_receipts(kernel, dest)
        kernel_payload_objects(kernel, dest, lab)
        binding = root26.bound_data(lab, json.loads((kernel / "nx-geometry.json").read_text()))
        if binding:
            import shutil

            for name in ["ZornVerifiedRootTable26.o", "ZornVerifiedRootPolicyBytes26.o"]:
                shutil.copyfile(binding / name, dest / "verified-root-policy" / name)
        if capture == "R10-host":
            import early_security26

            require(output is not None and trace is not None and
                    trace.resolve().is_relative_to(lab.resolve() / ("r11" if target_trust is not None else "r10")), "Host security staging only")
            early_security26.stage_host_objects(kernel, dest, trace, target=target_trust)
        elif trace is not None:
            if capture == "R10":
                import capture10 as progress26
            elif capture == "R9":
                import capture9 as progress26
            elif capture == "R8":
                import capture8 as progress26
            elif capture == "R7":
                import capture7 as progress26
            elif capture:
                import capture26 as progress26
            else:
                import progress26
            require(output is not None, "Diagnostic relink needs original verified inputs")
            if migration_resume:
                import migration26

                if metal_mount:
                    import metal_mount26
                    metal_mount26.compile_trace(kernel, dest, trace, buddy=buddy, isolated=bool(isolated_seed), ram_trace=ram_trace,k80_identity=k80_identity)
                else:
                    migration26.compile_trace(kernel, dest, trace)
            else:
                progress26.compile_trace(kernel, dest, trace)
        if no_timeout:
            require(capture == "R10" and trace is not None, "Unlimited mode requires R10 diagnostics")
            import timeout26

            timeout26.compile_trial(ref, kernel, dest, trace)
        if touch_gpio:
            require(migration_resume and trace is not None, "Touch runtime requires explicit migration build")
            import touch_gpio26

            touch_gpio26.compile_touch(kernel, dest, trace, height_fill=iphone_display)
        if gpu_prepare:
            import gpu_prepare26
            gpu_prepare26.stage_objects(kernel,dest,trace,ram_trace=ram_trace,k80_identity=k80_identity)
        if iphone_display:
            import iphone_display26
            iphone_display26.compile_display(kernel,dest,trace)
        if ram_trace and not isolated_seed:
            import resume_cow26
            resume_cow26.compile_media(dest,trace)
            import live_cdc26
            live_cdc26.compile_usb(kernel,dest,trace)
            import desktop10
            desktop10.bundle(trace,dest,receipts)
        if isolated_seed:
            import setup_ram26
            setup_ram26.compile_media(dest, trace, isolated_seed, ram_trace=ram_trace)
        link26.configure_linker(k["stage_link"])
        try:
            k["stage_link"](dest, k["detect_sdk"](None))
            if output is not None:
                link26.publish(dest, trace if trace is not None else output, geom, receipts)
        finally:
            audit_log = trace if trace is not None else lab
            for log in (dest / "logs").glob("*.log"):
                (audit_log / ("audit-" + log.name)).write_bytes(log.read_bytes())
            p = dest / "kernel/link.filelist"
            if p.is_file():
                (audit_log / "audit-filelist.txt").write_text(p.read_text().replace(str(dest), "$AUDIT"))


def kernel_payload_objects(kernel, dest, lab):
    """Assemble data-only units with the same kernel ABI as the consuming objects."""
    import struct
    import subprocess

    from firmware26 import sha

    report = {}
    for name in (
        "ath12k-wifi-objs/ZornWifiFwData",
        "ath12k-wifi-objs/ZornWifiDiagData",
        "ath12k-wifi-objs/ZornWpaSupplicantData",
        "poster-init/ZornPosterInitData",
        "native-metal-r3/ZornMetalBundleData",
        "zorn-audio-objs/ZornMav25FwData",
    ):
        src = kernel / (name + ".S")
        original = src.with_suffix(".o")
        target = dest / (name + ".o")
        require(
            src.is_file() and original.is_file() and not src.is_symlink(),
            "Missing bundle assembly: " + name,
        )
        subprocess.run(
            [
                "xcrun",
                "--sdk",
                "iphoneos",
                "clang",
                "-target",
                "arm64e-apple-ios26.0",
                "-mkernel",
                "-c",
                "-x",
                "assembler-with-cpp",
                str(src),
                "-o",
                str(target),
            ],
            check=True,
        )
        old = original.read_bytes()
        new = target.read_bytes()
        magic, arch, abi, kind = struct.unpack_from("<IIII", new)
        require(
            (magic, arch, abi, kind) == (0xFEEDFACF, 0x0100000C, 0xC0000002, 1),
            "Bad kernel object: " + name,
        )
        require(
            old[:8] == new[:8] and old[12:] == new[12:],
            "Object data or symbol layout changed during ABI rebuild: " + name,
        )
        report[name] = {
            "source_sha256": sha(original),
            "kernel_sha256": sha(target),
            "matching_content_outside_cpu_subtype": True,
            "abi": "arm64e.kernel",
        }
    (lab / "kernel-abi.json").write_text(json.dumps(report, indent=2) + "\n")
