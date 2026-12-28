"""Build SM8650 board objects without importing the Redmi storage geometry."""

import json
import runpy
from pathlib import Path

import platform26
import root26
import sources
from firmware26 import CORE_PIN, require, revision
from geometry26 import gpt_headers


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


def compile_board(ref, cache, lab, snapshots, jobs=6, root=None):
    require(revision(ref) == sources.K80 and revision(lab / "UniXNU") == CORE_PIN, "Source revisions")
    dest = lab / "kernel"
    k = runpy.run_path(str(ref / "scripts/build-zorn-ios26-kernel.py"))
    pins = json.loads(
        (ref / "profiles/os" / sources.PROFILE / "from-scratch-upstreams.json").read_text()
    )["upstreams"]
    up = sources.fetch(cache, pins)
    orig = json.loads(k["BOARD_MANIFEST"].read_text())
    inc = dest / "nx-headers"
    inc.mkdir(exist_ok=True)
    geom = root26.headers(ref, lab, snapshots, inc, root)
    gpt_headers(inc, geom)
    service = dest / "NX721JTouchEventService26.cpp"
    source = (ref / "native/ios26/board/ZornTouchEventService26.cpp").read_text()
    require(source.count("Redmi K80 FT3683 Touchscreen") == 1, "Unexpected HID provider")
    service.write_text(source.replace("Redmi K80 FT3683 Touchscreen", "Nubia Z60 Ultra Goodix Berlin"))
    ufs = port_ufs(ref, dest, geom)
    overrides = platform26.board_sources(ref, dest)
    overrides["ZornUiSceneService269.cpp"] = platform26.touch_observers(
        ref, dest, overrides["ZornUfsOwner26.cpp"]
    )
    subset = []
    for u in orig["units"]:
        name = Path(u["source"]).name
        if name in (
            "ZornTouchHost26.cpp",
            "ZornTouchBoard26.cpp",
            "ZornPlatformRecordStart26.cpp",
        ) or name.startswith("ZornFt3683"):
            continue
        if name == "ZornUfsCore26.cpp":
            u["source"] = str(ufs)
        if name == "ZornTouchEventService26.cpp":
            u["source"] = str(service)
        if name == "ZornHfsRoot26.cpp":
            require(
                {"ZORN26_SIGNED_ROOT_POLICY", "ZORN26_SIGNED_NATIVE_ROOT"} <= set(u["defines"]),
                "Signed root flags",
            )
        if name == "ZornTouchPlatform26.cpp":
            u["source"] = str(Path(__file__).resolve().with_name("NX721JTouch26.cpp"))
            u["output"] = "1305-NX721JTouch26.cpo"
        if name in overrides:
            u["source"] = str(overrides[name])
        subset.append(u)
    require(sum(u["source"] == str(ufs) for u in subset) == 1, "No UFS core")
    manifest = dest / "nx-board-compile.json"
    manifest.write_text(json.dumps({"units": subset}, indent=2) + "\n")
    # Don't let an earlier successful compile hide a newly rejected unit.
    for u in subset:
        name = u["output"]
        require(Path(name).name == name and name.endswith((".o", ".cpo")), "Invalid board object")
        (dest / "board-objs" / name).unlink(missing_ok=True)
    (dest / "nx-geometry.json").write_text(json.dumps(geom, indent=2) + "\n")
    gpu = lab / "firmware/gpu"
    if gpu.is_dir():
        from firmware26 import sha

        expected = json.loads((ref / "native/gpu-owned/firmware-pins.json").read_text())
        for component in expected.values():
            binary = gpu / Path(component["path"]).name
            require(
                binary.is_file()
                and binary.stat().st_size == component["bytes"]
                and sha(binary) == component["sha256"],
                f"GPU firmware revision mismatch: {binary.name}",
            )
    else:
        gpu = lab / "linux-firmware/gpu"
    stage = k["stage_board"]
    stage.__globals__["BOARD_MANIFEST"] = manifest
    stage(up, dest, lab / "UniXNU", k["detect_sdk"](None), jobs, gpu, gen_dev_dir=inc)
