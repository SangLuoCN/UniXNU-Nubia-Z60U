"""Validate the ADT against this NX721J kernel's generic GICv3 driver."""

import runpy
import struct
from pathlib import Path


def check(data, ref):
    reader = runpy.run_path(str(Path(ref) / "scripts/build-zorn-ios26-adt.py"))
    tree, end = reader["parse_adt"](data)
    if end != len(data):
        raise ValueError("Unexpected ADT tail")

    def props(path):
        entry = reader["find_node"](tree, path)
        if entry is None:
            raise ValueError("Missing or ambiguous ADT node " + path)
        fields = dict(entry[0])
        if len(fields) != len(entry[0]):
            raise ValueError("Duplicate properties at " + path)
        return fields

    arm = props("/arm-io")
    gic = props("/arm-io/gic")
    if reader["find_node"](tree, "/arm-io/intc") is not None:
        raise ValueError("Conflicting interrupt controller")
    if (
        arm.get("device_type") != b"arm-io\0"
        or gic.get("compatible") != b"arm,gic-v3\0"
        or len(arm.get("ranges", b"")) != 24
        or len(gic.get("reg", b"")) != 32
        or len(gic.get("redistributor-stride", b"")) != 8
    ):
        raise ValueError("Unexpected GIC property format")
    child, base, length = struct.unpack("<3Q", arm["ranges"])
    dist, dsize, redist, rsize = struct.unpack("<4Q", gic["reg"])
    (stride,) = struct.unpack("<Q", gic["redistributor-stride"])
    if child != 0 or not base or max(dist + dsize, redist + rsize) > length:
        raise ValueError("GIC outside arm-io")
    # The driver adds pe_arm_get_soc_base_phys() to each relative offset.
    actual = (base + dist, dsize, base + redist, rsize, stride)
    if actual != (0x17100000, 0x10000, 0x17180000, 0x200000, 0x40000):
        raise ValueError("NX721J GIC address, length or stride mismatch")
    if len(props("/cpus/cpu0").get("reg", b"")) != 4 or props("/cpus/cpu0")["reg"] != bytes(4):
        raise ValueError("CPU0 missing or invalid")
    return {
        "path": "/arm-io/gic",
        "dist": hex(base + dist),
        "redist": hex(base + redist),
        "stride": hex(stride),
        "frames": rsize // stride,
    }
