"""NX721J hardware ADT and matching K80 root-consumer contract, for host use."""

import json
import re
import runpy
import struct
from argparse import Namespace
from pathlib import Path

import check_gic
import check_interrupts
import media_dt26
from firmware26 import require
from geometry26 import geometry

HERE = Path(__file__).resolve().parent
COMPATIBLE = b"zte,nx721j\0qcom,pineapple\0qcom,sm8650\0"


def board_tree(ref, bound=None, *, single_use=False):
    hw = runpy.run_path(str(HERE.parent / "scripts/make-nx721j-adt.py"))
    k = runpy.run_path(str(ref / "scripts/build-zorn-ios26-adt.py"))
    options = Namespace(
        arm_io_base=0x01000000,
        arm_io_size=0x18000000,
        darwinboot26=True,
        dram_base=0,
        dram_size=0,
        owned_memory_size=8 << 30,
        single_use=single_use,
        root_match_volume_uuid=None,
        unique_chip_id=None,
        data_ramdisk=False,
        packed_data_ramdisk=False,
        trust_cache=True,
        psci_method="smc",
        iokit_irq=True,
        model="Nubia Z60 Ultra NX721J",
        product_name="Nubia Z60 Ultra",
        product_model="zte,nx721j",
    )
    # The memory size is an allocation request. Firmware fills both DRAM fields.
    raw = hw["build_tree"](options, hw["CPU_REGS"])
    tree, end = k["parse_adt"](raw)
    require(end == len(raw), "Invalid NX721J ADT")

    def replace(node, key, value):
        props = node[0]
        (i,) = [i for i, (name, _) in enumerate(props) if name == key]
        props[i] = (key, value)

    replace(tree, "compatible", COMPATIBLE)
    method = dict(k["find_node"](tree, "/psci")[0])["method"]
    k["find_node"](tree, "/chosen")[0].append(("psci-method", method))
    arm = k["find_node"](tree, "/arm-io")
    hc = k["find_node"](tree, "/arm-io/ufshc")
    hc[0].extend([("iommus", struct.pack("<III", 2, 0x60, 0)), ("dma-coherent", b"")])
    smmu = hw["node"](
        "apps-smmu",
        [
            ("compatible", b"qcom,qsmmu-v500\0"),
            ("reg", struct.pack("<QQ", 0x15000000 - options.arm_io_base, 0x100000)),
            ("AAPL,phandle", struct.pack("<I", 2)),
            ("#iommu-cells", struct.pack("<I", 2)),
            ("dma-coherent", b""),
        ],
    )
    arm[1].append(k["parse_adt"](smmu)[0])
    for dev in ("gpu", "gmu"):
        values = media_dt26.props(dev, options.arm_io_base)
        arm[1].append(k["parse_adt"](hw["node"](dev, list(values.items())))[0])
    # Only the compatible string in the actual NX721J base DTB. No claim
    # of an SCM interface version not explicitly described by that input.
    scm = hw["node"]("qcom_scm", [("compatible", b"qcom,scm\0")])
    tree[1].append(k["parse_adt"](hw["node"]("firmware", [], [scm]))[0])
    if bound is not None:
        require(bound["root_bound"], "Cannot use unbound root geometry")
        chosen = k["find_node"](tree, "/chosen")[0]
        digest = bytes.fromhex(bound["root_image_sha256"])
        require(len(digest) == 32 and any(digest), "Invalid root digest")
        chosen.extend(
            [
                ("zorn26,root-image-sha256", digest),
                (
                    "zorn26,root-window",
                    struct.pack(
                        "<QQI",
                        bound["root_absolute_byte_start"],
                        bound["root_bytes"],
                        bound["root_mdev_index"],
                    ),
                ),
            ]
        )

    def encode(node):
        return k["encode_node"](node[0], [encode(c) for c in node[1]])

    blob = encode(tree)
    verify(ref, blob)
    return blob


def verify(ref, blob, header=None, *, k80_identity=False):
    k = runpy.run_path(str(ref / "scripts/build-zorn-ios26-adt.py"))
    check_gic.check(blob, ref)
    check_interrupts.check(blob, ref)
    t = check_interrupts.nodes(blob, ref)
    chosen = t["/chosen"]
    require(chosen.get("psci-method") == t["/psci"]["method"] == b"smc\0", "Inconsistent PSCI handoff")
    if k80_identity:
        import k80_identity26
        require(header is not None, "Exact kernel board contract required")
        k80_identity26.verify_nodes(ref,t)
    else:
        require(t[""]["compatible"] == COMPATIBLE, "Wrong target")
    require(t["/chosen/memory-map"].get("TrustCache") == bytes(16), "TrustCache reservation")
    require(
        not any(key.startswith(("RAMDisk", "PackedRAMDisk")) for key in t["/chosen/memory-map"]),
        "Competing md slot",
    )
    require(
        len(chosen["random-seed"]) == 256 and chosen["dram-size"] == chosen["dram-base"] == bytes(8),
        "Handoff fields",
    )
    require(
        t["/arm-io/ufshc"]["iommus"] == struct.pack("<III", 2, 0x60, 0)
        and t["/arm-io/apps-smmu"]["AAPL,phandle"] == struct.pack("<I", 2),
        "UFS stream",
    )
    # Mirror the coverage test used by ZornRootStartup26. The kernel
    # additionally checks the real IODeviceMemory descriptors at runtime.
    _, base, span = struct.unpack("<QQQ", t["/arm-io"]["ranges"])
    require(t["/firmware/qcom_scm"]["compatible"] == b"qcom,scm\0", "Unexpected SCM revision")
    for dev in ("gpu", "gmu"):
        node = t["/arm-io/" + dev]
        require(
            all(node.get(k) == v for k, v in media_dt26.props(dev, base).items()),
            "Invalid GPU resource " + dev,
        )
        require(
            all(pos + width <= span for pos, width in struct.iter_unpack("<QQ", node["reg"])),
            "Bus bounds",
        )
    for name, start, size in [("ufshc", 0x1D84000, 0x3000), ("apps-smmu", 0x15000000, 0xD0000)]:
        pairs = list(struct.iter_unpack("<QQ", t["/arm-io/" + name]["reg"]))
        require(
            all(off + n <= span for off, n in pairs)
            and sum(base + off <= start and start + size <= base + off + n for off, n in pairs) == 1,
            "Uncovered or ambiguous resource " + name,
        )
    require(all(chosen.get(name) == v for name, v in k["empty_nvram_proxy"]()), "NVRAM handoff")
    for i in range(8):
        require(t[f"/cpus/cpu{i}"]["reg"] == struct.pack("<I", i << 8), "CPU affinity")
    if header is not None:
        for name, value in [
            ("NativeCompatible", t[""]["compatible"]),
            ("ImageSha256", chosen["zorn26,root-image-sha256"]),
            ("WindowBytes", chosen["zorn26,root-window"]),
        ]:
            require(k["parse_c_byte_array"](header, name) == value, "Root consumer mismatch: " + name)
    return t


def bind(ref, snapshots, root, dest):
    g = geometry(ref, snapshots, root)
    dest.mkdir(parents=True, exist_ok=False)
    path = dest / "device-geometry.json"
    path.write_text(json.dumps(g, indent=2) + "\n")
    k = runpy.run_path(str(ref / "scripts/build-zorn-ios26-kernel.py"))
    inc, _ = k["generate_device_geometry_headers"](dest, path)
    hdr = inc / "ZornRootWindow26.h"
    text = board_compatible(hdr.read_text())
    blob = board_tree(ref, g)
    verify(ref, blob, text)
    hdr.write_text(text)
    (dest / "kernel.macho.adt").write_bytes(blob)
    return inc


def board_compatible(text):
    # Preserve the exact byte comparison in ZornRootPlatform26::stage.
    values = ",".join(hex(v) for v in COMPATIBLE)
    result, n = re.subn(
        r"NativeCompatible\[\] = \{[^}]+\};", "NativeCompatible[] = {" + values + "};", text
    )
    require(n == 1, "Missing unique NativeCompatible")
    return result
