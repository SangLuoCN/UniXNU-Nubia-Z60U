"""Cross-check the NX721J firmware carveouts and SM8650 resource layout.

The base DTB index is the one recorded in the existing NX721J bring-up notes.
This does not assert that a device has selected this overlay at runtime.
"""

import hashlib
import struct
import subprocess
import tempfile
from pathlib import Path

from firmware26 import require

BASE_SHA = "8c0c76fee8175e933f7ef77c29320e04ab67b45f3a75c7fd6df88e4fbc8286ce"
OVERLAY_SHA = "597da8f3d2ee4097e28ebbf61bcc6ba672f2551702d1f0cc355b92e1c7c7e133"
GPU = "/soc/qcom,kgsl-3d0@3d00000"
GMU = "/soc/qcom,gmu@3d69000"
VPU = "/soc/qcom,vidc@aa00000"
ZAP = "/reserved-memory/gpu_microcode_region@9b09a000"
VIDEO = "/reserved-memory/video_region@9bb00000"
ZAP_REG = [0x9B09A000, 8192]
VIDEO_REG = [0x9BB00000, 8 << 20]
WINDOWS = {
    "gpu": {
        "kgsl_3d0_reg_memory": [0x3D00000, 0x40000],
        "rscc": [0x3D50000, 65536],
        "cx_misc": [0x3D9E000, 8192],
    },
    "gmu": {"gmu": [0x3D68000, 0x37000], "gmu_pdc": [0xB280000, 65536]},
}
IRQS = {"gpu": [0, 300, 4], "gmu": [0, 304, 4, 0, 305, 4]}
NAMES = {"gpu": ["kgsl_3d0_irq"], "gmu": ["hfi", "gmu"]}
COMPAT = {"gpu": ["qcom,adreno-gpu-gen7-9-1", "qcom,kgsl-3d0"], "gmu": ["qcom,gen7-gmu"]}
CHIP = 0x43051401
FREQ = [260000000, 64, 625000000, 128]


def inspect(root):
    with (root / "vendor_boot.img").open("rb") as fd:
        header = fd.read(4096)
        require(
            header[:8] == b"VNDRBOOT" and struct.unpack_from("<II", header, 8) == (4, 4096), "Vendor boot"
        )
        size = struct.unpack_from("<I", header, 24)[0]
        fd.seek(4096 + (size + 4095) // 4096 * 4096)
        span = struct.unpack_from("<I", header, 2100)[0]
        require(40 <= span < 32 << 20, "DTB length")
        blob = fd.read(span)
    at = 0
    for _ in range(3):
        magic, n = struct.unpack_from(">II", blob, at)
        require(magic == 0xD00DFEED and 40 <= n <= len(blob) - at, "Bad DTB")
        dt = blob[at : at + n]
        at += n
    with (root / "dtbo.img").open("rb") as fd:
        magic, size, header_len, width, count, start = struct.unpack(">6I", fd.read(24))
        require(
            (magic, header_len, width) == (0xD7B7AB1E, 32, 32)
            and 16 < count
            and start + count * width <= size,
            "DTBO",
        )
        fd.seek(start + 16 * width)
        n, pos = struct.unpack(">II", fd.read(8))
        require(pos + n <= size and n < 8 << 20, "DTBO offset")
        fd.seek(pos)
        overlay = fd.read(n)
    require(
        hashlib.sha256(dt).hexdigest() == BASE_SHA and hashlib.sha256(overlay).hexdigest() == OVERLAY_SHA,
        "Different DT release",
    )
    with tempfile.TemporaryDirectory() as td:
        path = Path(td) / "base.dtb"
        path.write_bytes(dt)

        def get(node, key, fmt="x"):
            line = subprocess.check_output(["fdtget", "-t", fmt, path, node, key], text=True).strip()
            return line.split() if fmt == "s" else [int(x, 16) for x in line.split()]

        require(
            get(GPU, "qcom,chipid") == [CHIP] and get(GPU, "qcom,gpu-model", "s") == ["Adreno750v2"],
            "GPU ID",
        )
        require(
            get(GPU, "qcom,ubwc-mode") == [4] and get(GPU, "qcom,min-access-length") == [32],
            "GPU properties",
        )
        for dev, node in [("gpu", GPU), ("gmu", GMU)]:
            names = get(node, "reg-names", "s")
            raw = get(node, "reg")
            require(len(raw) == 2 * len(names) and len(set(names)) == len(names), "DT range shape")
            ranges = {s: raw[i * 2 : i * 2 + 2] for i, s in enumerate(names)}
            require(all(ranges[n] == v for n, v in WINDOWS[dev].items()), "GPU register mismatch")
            require(
                get(node, "compatible", "s") == COMPAT[dev]
                and get(node, "interrupts") == IRQS[dev]
                and get(node, "interrupt-names", "s") == NAMES[dev],
                "GPU DT mismatch",
            )
        require(get(GMU, "qcom,gmu-freq-table") == FREQ, "GMU rates")
        require(get("/firmware/qcom_scm", "compatible", "s") == ["qcom,scm"], "SCM")
        for node, region, values in [(GPU + "/zap-shader", ZAP, ZAP_REG), (VPU, VIDEO, VIDEO_REG)]:
            require(
                get(node, "memory-region") == get(region, "phandle")
                and get(region, "no-map") == []
                and get(region, "reg") == [0, values[0], 0, values[1]],
                "Firmware reserved memory",
            )
        require(
            get(VPU, "reg") == [0xAA00000, 0xF0000] and get(VPU, "interrupts") == [0, 174, 4],
            "VPU interface",
        )
        path.write_bytes(overlay)
        touch = "/fragment@76/__overlay__/goodix-berlin@0"
        require(
            get(touch, "goodix,firmware-name", "s") == ["goodix_firmware_9916r.bin"], "Goodix firmware"
        )
        return {
            "base_index": 2,
            "dtbo_index": 16,
            "dtb_sha256": BASE_SHA,
            "dtbo_sha256": OVERLAY_SHA,
            "chip_id": hex(CHIP),
            "gpu_model": "Adreno750v2",
            "windows": WINDOWS,
            "interrupts": IRQS,
            "zap": ZAP_REG,
            "iris": VIDEO_REG,
            "scm_compatible": ["qcom,scm"],
            "live_overlay_verified": False,
            "touch_max": [get(touch, "goodix,panel-max-x")[0], get(touch, "goodix,panel-max-y")[0]],
        }


def cells(values):
    return struct.pack("<" + "I" * len(values), *values)


def props(name, base):
    def strings(seq):
        return b"".join(s.encode("ascii") + b"\0" for s in seq)

    out = {
        "compatible": strings(COMPAT[name]),
        "reg-names": strings(WINDOWS[name]),
        "reg": b"".join(struct.pack("<QQ", a - base, n) for a, n in WINDOWS[name].values()),
        "interrupts": cells(IRQS[name]),
        "interrupt-names": strings(NAMES[name]),
        "interrupt-parent": cells([1]),
    }
    if name == "gpu":
        out.update(
            {
                "qcom,chipid": cells([CHIP]),
                "qcom,min-access-length": cells([32]),
                "qcom,ubwc-mode": cells([4]),
                "zorn,zap-reservation": struct.pack("<QQ", *ZAP_REG),
                "zorn,zap-no-map": cells([1]),
            }
        )
    else:
        out["qcom,gmu-freq-table"] = cells(FREQ)
    return out
