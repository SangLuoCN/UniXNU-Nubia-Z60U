"""Build SM8650 board objects without importing the Redmi storage geometry."""

import json
import runpy
from pathlib import Path

import sources
from firmware26 import CORE_PIN, require, revision
from geometry26 import geometry, gpt_headers

ROOT_UNITS = {"ZornHfsRoot26.cpp", "ZornRootPlatform26.cpp"}


def port_ufs(ref, dest, geom):
    # The K80 log location is inside the retained NX721J 24A446 OS window.
    # Restrict outbound transfers to the original persistent-Data allowlist.
    # Never arm K80 log, recovery/misc, or legacy writable Data commands.
    src = (ref / "native/ios26/board/ZornUfsCore26.cpp").read_text()
    hook = "  *ocs = 15;\n  if (!houjiUfsReadCommandAllowed("
    require(src.count(hook) == 1, "Unexpected UFS submit path")
    src = src.replace(
        hook,
        """  *ocs = 15;
  if (direction == 1 && !writableCommandAllowed(gHost.virt+kUcdOffset,direction,dataBytes))
    return kIOReturnNotPermitted;
  if (!houjiUfsReadCommandAllowed(""",
    )
    src += f"""
static_assert(kZornUnixnuFirst == {geom["unixnu_first_lba"]}ULL && kZornUnixnuLast == {geom["unixnu_last_lba"]}ULL);
static_assert(ZornPlatformGpt26::BackupHeaderLba == {geom["backup_header_lba"]}U &&
              ZornPlatformGpt26::BackupEntriesLba == {geom["backup_entries_lba"]}U);
static_assert(ZornUfsCore26::writableFirst == {geom["persistent_data_absolute_lba"]}ULL);
static_assert(ZornUfsCore26::writableBlocks == {geom["data_blocks_including_metadata"]}ULL);
"""
    dst = dest / "NX721JUfsCore26.cpp"
    dst.write_text(src)
    return dst


def compile_board(ref, cache, lab, snapshots, jobs=6):
    require(revision(ref) == sources.K80 and revision(lab / "UniXNU") == CORE_PIN, "Source revisions")
    dest = lab / "kernel"
    k = runpy.run_path(str(ref / "scripts/build-zorn-ios26-kernel.py"))
    pins = json.loads(
        (ref / "profiles/os" / sources.PROFILE / "from-scratch-upstreams.json").read_text()
    )["upstreams"]
    up = sources.fetch(cache, pins)
    orig = json.loads(k["BOARD_MANIFEST"].read_text())
    geom = geometry(ref, snapshots)
    inc = dest / "nx-headers"
    gpt_headers(inc, geom)
    # RootStartup and UfsOwner use only the window predicate. No volume
    # identity is manufactured here. The header() predicate requires bind().
    (inc / "ZornRootWindow26.h").write_text("#error Missing verified NX721J root volume\n")
    (inc / "ZornHfsImage26.h").write_text(f"""#pragma once
#include <stdint.h>
namespace ZornHfsImage26 {{
constexpr uint64_t Bytes={geom["root_bytes"]}ULL;
constexpr uint64_t Start={geom["root_absolute_byte_start"]}ULL;
static_assert((Start & 4095)==0 && ((Start+Bytes-1)>>12)<=0xffffffffULL);
static inline bool window(int index,uint64_t start,uint64_t bytes) {{
    return index=={geom["root_mdev_index"]} && start==Start && bytes==Bytes;
}}
}}
""")
    ufs = port_ufs(ref, dest, geom)
    subset = []
    for u in orig["units"]:
        name = Path(u["source"]).name
        if name in ROOT_UNITS or name.startswith(("ZornTouch", "ZornFt3683", "ZornPlatformRecordStart")):
            continue
        if name == "ZornUfsCore26.cpp":
            u["source"] = str(ufs)
        subset.append(u)
    require(sum(u["source"] == str(ufs) for u in subset) == 1, "No UFS core")
    manifest = dest / "nx-board-compile.json"
    manifest.write_text(json.dumps({"units": subset}, indent=2) + "\n")
    stage = k["stage_board"]
    stage.__globals__["BOARD_MANIFEST"] = manifest
    stage(
        up, dest, lab / "UniXNU", k["detect_sdk"](None), jobs, lab / "linux-firmware/gpu", gen_dev_dir=inc
    )
