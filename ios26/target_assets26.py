"""Fixed NX721J input profile for the SM8650 board and the XNU runtime.

K80 sources are read-only. Only model-specific expected data changes. Stock
firmware, signed metadata, hardware authentication and readback stay intact.
"""

import json
import runpy
import shutil
import subprocess
import zlib
from pathlib import Path

import sources
from firmware26 import require, revision, sha
from oem26 import PROFILE, check_pack
from platform26 import once

SQE = "gen70900_sqe.fw"
ZAP = "gen70900_zap.mbn"
IRIS = "vpu33_4v.mbn"


def select(ref, lab):
    require(revision(ref) == sources.K80, "K80 pin")
    folder = lab / "firmware"
    check_pack(folder)
    k = runpy.run_path(str(ref / "scripts/build-zorn-ios26-kernel.py"))
    meta, code, _, m, c = k["_extract_zap_elf_assets"](folder / "gpu" / ZAP)
    require(
        len(meta) == 4044
        and len(code) == 1072
        and m == PROFILE["zap_metadata_sha256"]
        and c == PROFILE["zap_segment_sha256"]
        and zlib.crc32(code) == 0xEF6CC69B,
        "ZAP layout",
    )
    sqe = folder / "gpu" / SQE
    require(sqe.stat().st_size - 4 <= 21 * 4096 and sqe.read_bytes()[:4] == bytes(4), "SQE fixed pages")
    return folder


def packed(hexstr):
    return ",".join(f"0x{b:02x}" for b in bytes.fromhex(hexstr))


def gpu_sources(ref, lab):
    """Select the same board-specific constants for both runtime translation units."""
    fw = select(ref, lab)
    raw = (fw / "gpu" / SQE).read_bytes()
    count, expected = PROFILE["files"]["gpu/" + SQE]
    profile = json.loads((ref / "native/gpu-owned/firmware-pins.json").read_text())
    orig = profile["sqe"]
    require(orig["bytes"] == 85300 and zlib.crc32(raw) == 0x3CAF7032, "Unexpected stock revision")
    arch = "iokit/Kernel/houji-ufs-root"
    repo = ref / "patches/ios26-from-scratch/k80-xnu-overlay" / arch
    kernel = lab / "kernel"
    xnu = kernel / "xnu-src" / arch
    board = ref / "native/ios26/board/include"
    staged = kernel / "nx-board-include"
    if not staged.exists():
        shutil.copytree(board, staged)

    def emit(name, base, target, replacements):
        old = (base / name).read_text()
        text = old
        for before, after in replacements:
            text = once(text, before, after)
        require((target / name).read_text() in (old, text), "Unexpected staged source: " + name)
        if (target / name).read_text() != text:
            (target / name).write_text(text)

    for base, target in ((repo, xnu), (board, staged)):
        emit(
            "GpuCodeMemory.h",
            base,
            target,
            [
                ("HCC_SQE_BYTES=85300", f"HCC_SQE_BYTES={count}"),
                ("0xb2840b8d", f"0x{zlib.crc32(raw):08x}"),
            ],
        )
        emit(
            "houji_native_full_host_graph.h",
            base,
            target,
            [("FHG_SQE_BYTES 85300u", f"FHG_SQE_BYTES {count}u")],
        )
    emit("houji_native_full_host_graph.c", repo, xnu, [(packed(orig["sha256"]), packed(expected))])
    emit("GpuZapLoad.h", repo, xnu, [("0xc73aee66u", "0x32122037u")])
    emit("GpuZapLoad.h", board, staged, [("0xc4ca6dbeu", "0x32122037u")])
    return staged


def xnu_headers(ref, lab):
    fw = select(ref, lab)
    gpu_sources(ref, lab)
    k = runpy.run_path(str(ref / "scripts/build-zorn-ios26-kernel.py"))
    k["generate_gpu_fw_headers"](fw / "gpu", lab / "kernel")


def iris(ref, lab, k, dest, c, cpp):
    fw = select(ref, lab)
    target = lab / "nx721j-media"
    (target / "scripts").mkdir(exist_ok=True, parents=True)
    for name in ["drivers", "native"]:
        folder = target / name
        if not folder.exists():
            folder.symlink_to(ref / name, target_is_directory=True)
        require(folder.resolve() == (ref / name).resolve(), "Wrong media source")
    # K80 defines its board firmware identity as a constant in its script.
    # Use a separate board-specific copy, retaining the actual comparison.
    script = "build-qcom-iris.py"
    original = (ref / "scripts" / script).read_text()
    pin = json.loads((ref / "native/video/board/firmware.json").read_text())["sha256"]
    want = PROFILE["files"]["iris/" + IRIS][1]
    native = once(original, f"EXPECTED_FW_SHA256 = '{pin}'", f"EXPECTED_FW_SHA256 = '{want}'")
    require(native.replace(want, pin) == original, "Unexpected Iris script delta")
    (target / "scripts" / script).write_text(native)
    stage = k["stage_iris"]
    stage.__globals__["REPO"] = target
    image = fw / "iris" / IRIS
    stage(dest, c, cpp, image)
    obj = dest / "qcom-iris-objs/zorn_iris_fw.o"
    require(image.read_bytes() in obj.read_bytes(), "Iris object readback mismatch")


def verify_objects(ref, lab):
    """Verify actual input data and consumer ABI in the linkable objects."""
    import hashlib

    fw = select(ref, lab)
    k = runpy.run_path(str(ref / "scripts/build-zorn-ios26-kernel.py"))
    kernel = lab / "kernel"
    board = kernel / "board-objs"
    media = kernel / "qcom-iris-objs"
    gpu = fw / "gpu"
    (cp,) = board.glob("*-ZornGen7FirmwareAssets26.cpo")
    video = media / "zorn_iris_fw.o"
    (zap,) = board.glob("*-ZornGen7ZapOwner26.cpo")
    exe = kernel / "obj26/DEVELOPMENT_ARM64_ZORN/iokit/DEVELOPMENT/houji_full_host_runtime.o"
    check = exe.read_bytes()
    for name in ("gmu_gen70900.bin", SQE, "gen70900_aqe.fw"):
        data = (gpu / name).read_bytes()
        require(data in cp.read_bytes(), "Embedded payload changed: " + name)
        require(hashlib.sha256(data).digest() in check, "No runtime firmware digest: " + name)
    k80 = json.loads((ref / "native/gpu-owned/firmware-pins.json").read_text())
    require(bytes.fromhex(k80["sqe"]["sha256"]) not in check, "Stale K80 SQE runtime digest")
    metadata, segment, *_ = k["_extract_zap_elf_assets"](gpu / ZAP)
    for obj in (zap, exe.parent / "HoujiUfsRead.cpo"):
        require(
            metadata in obj.read_bytes() and segment in obj.read_bytes(), "ZAP bytes changed: " + obj.name
        )
    require((fw / "iris" / IRIS).read_bytes() in video.read_bytes(), "Iris readback failed")

    def symbols(obj):
        return subprocess.check_output(["xcrun", "nm", "-u", obj], text=True)

    require("authenticateZap" in symbols(zap), "Missing actual ZAP authentication call")
    iris = symbols(media / "zorn_iris_ZornIrisDevice26.cpo")
    require(
        all(
            x in iris
            for x in (
                "_qcom_mdt_metadata",
                "_qcom_mdt_place",
                "_qcom_mdt_parse",
                "_zorn_iris_fw_start",
                "_zorn_iris_fw_end",
            )
        ),
        "Iris firmware not consumed",
    )
    hashes = {p.name: sha(p) for p in [exe, cp, zap, video, media / "zorn_iris_ZornIrisDevice26.cpo"]}
    (lab / "oem-objects.json").write_text(json.dumps(hashes, indent=2) + "\n")
    print("PASS NX721J firmware readback and consumer symbols: GMU, SQE, AQE, ZAP, Iris")


def selftest(ref, lab, tmp):
    import tempfile

    here = Path(__file__).resolve().parent
    fw = select(ref, lab)
    subprocess.run(
        [
            "xcrun",
            "--sdk",
            "macosx",
            "clang",
            "-std=c11",
            "-Wall",
            "-Werror",
            "-fsanitize=address,undefined",
            "-iquote",
            lab / "kernel/nx-board-include",
            "-iquote",
            lab / "UniXNU/kits/ArmSmmu4K",
            here / "test_gpu26.c",
            "-o",
            tmp / "gpu26",
        ],
        check=True,
    )
    subprocess.run([tmp / "gpu26", fw / "gpu" / SQE, fw / "gpu/gen70900_aqe.fw"], check=True)
    with tempfile.TemporaryDirectory(dir=tmp) as scratch:
        fake = Path(scratch) / "negative-control"
        shutil.copytree(fw, fake)
        for name in PROFILE["files"]:
            target = fake / name
            original = target.read_bytes()
            target.write_bytes(original[:-1] + bytes([original[-1] ^ 1]))
            try:
                check_pack(fake)
            except ValueError as err:
                require(name in str(err), "Unexpected control failure")
            else:
                raise ValueError("Modified file accepted " + name)
            target.write_bytes(original)
        check_pack(fake)
    print("PASS 7/7 modified NX721J firmware inputs rejected")
    verify_objects(ref, lab)
