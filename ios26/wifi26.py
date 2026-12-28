# SPDX-License-Identifier: BSD-2-Clause-Patent
# K80 host-side supplicant stage from build-zorn-ios26-kernel.py, 87a1a27.
# Copyright (c) 2026 zorn port contributors. See LICENSE.k80.
import json
import re
import runpy
import shlex
import shutil
import subprocess
import sys

from firmware26 import require, revision
from sources import K80


def supplicant(ref, lab, jobs=6):
    require(revision(ref) == K80, "Wrong K80 revision")
    require(
        revision(ref / "drivers/Ath12kWifi") == "61c3fac122ccfdc54c4adc70eae93c545918928c", "WiFi pin"
    )
    k = runpy.run_path(str(ref / "scripts/build-zorn-ios26-kernel.py"))
    sdk = k["detect_sdk"](None)
    run = k["run"]
    mod_dir = lab / "Ath12kWifi"
    logs = lab / "kernel/logs/wifi"
    logs.mkdir(parents=True, exist_ok=True)
    wifi_out = lab / "kernel/ath12k-wifi-objs"
    wifi_out.mkdir(parents=True, exist_ok=True)
    clang = subprocess.check_output(["xcrun", "--sdk", "iphoneos", "--find", "clang"], text=True).strip()
    run([sys.executable, str(mod_dir / "tools/fetch-sources.py"), "--check"], log=logs / "locked.log")
    print("[wifi] building wpa_supplicant (arm64e-apple-ios26.0)", flush=True)
    run(
        [sys.executable, str(mod_dir / "tools/prepare-supplicant.py")],
        log=logs / "prepare-supplicant.log",
    )
    wpa_build = wifi_out / "wpa-ios26"
    wpa_build.mkdir(parents=True, exist_ok=True)
    wpa_src = mod_dir / "out/wpa-src/wpa_supplicant"
    (wpa_src / "wpa_supplicant").unlink(missing_ok=True)
    link_flags = ["-target", "arm64e-apple-ios26.0", "-isysroot", str(sdk)]
    extra_cflags = [
        "-O2",
        "-g",
        "-Wall",
        "-MMD",
        "-Werror=implicit-function-declaration",
        f"-I{mod_dir / 'include'}",
        f"-I{mod_dir / 'userspace'}",
        f"-I{wpa_src}",
        *link_flags,
    ]
    run(
        [
            "make",
            f"-j{jobs}",
            "wpa_supplicant",
            "V=1",
            f"CC={clang}",
            f"BUILDDIR={wpa_build}",
            f"EXTRA_CFLAGS={shlex.join(extra_cflags)}",
            f"LDFLAGS={shlex.join(link_flags)}",
        ],
        cwd=wpa_src,
        log=logs / "build-wpa.log",
    )
    wpa_bin = wifi_out / "wpa_supplicant"
    shutil.copy2(wpa_src / "wpa_supplicant", wpa_bin)
    run(
        [
            "codesign",
            "--force",
            "--sign",
            "-",
            "--timestamp=none",
            "--pagesize",
            "4096",
            "--identifier",
            "org.unixnu.zorn.wpa_supplicant",
            str(wpa_bin),
        ],
        log=logs / "sign-wpa.log",
    )
    cs_info = subprocess.check_output(
        ["codesign", "--display", "--verbose=4", str(wpa_bin)], stderr=subprocess.STDOUT, text=True
    )
    m_cd = re.search(r"^CDHash=([a-f0-9]{40})$", cs_info, re.MULTILINE)
    if not m_cd or "Page size=4096" not in cs_info:
        raise RuntimeError(f"Unexpected wpa_supplicant codesign output:\n{cs_info}")
    (wifi_out / "wpa-trust.json").write_text(
        json.dumps(
            {
                "binary": str(wpa_bin),
                "cdhash": m_cd.group(1),
                "bytes": wpa_bin.stat().st_size,
            },
            indent=2,
        )
        + "\n"
    )

    wpa_asm = wifi_out / "ZornWpaSupplicantData.S"
    wpa_asm.write_text(
        ".section __DATA,__const\n.p2align 4\n"
        ".globl _zorn_wpa_supplicant_start\n.globl _zorn_wpa_supplicant_end\n"
        "_zorn_wpa_supplicant_start:\n"
        f'    .incbin "{wpa_bin}"\n'
        "_zorn_wpa_supplicant_end:\n"
    )
    run(
        [
            clang,
            "-target",
            "arm64e-apple-ios26.0",
            "-c",
            "-x",
            "assembler-with-cpp",
            str(wpa_asm),
            "-o",
            str(wifi_out / "ZornWpaSupplicantData.o"),
        ],
        log=logs / "ZornWpaSupplicantData.log",
    )
