"""K80's MobileGestalt handoff, with distinct NX721J development MACs."""

import runpy
import struct

import check_interrupts
import sources
from firmware26 import require, revision, sha

ROLES = ("wifi0", "bluetooth0", "ethernet0")
GUIDE = "docs/handoff-2026-11-12-k80-ios26-cpu.md"


def properties(ref, geometry):
    require(revision(ref) == sources.K80, "Network handoff reference changed")
    api = runpy.run_path(str(ref / "scripts/build-zorn-ios26-adt.py"))
    # Explicit per-installation development identity, stable across boots.
    # These are not factory addresses and do not enable the radio hardware.
    seed = "nx721j-ios26-development:" + geometry["root_volume_uuid"]
    values = {"mac-address-" + role: api["derive_local_mac"](seed, role) for role in ROLES}
    require(len(set(values.values())) == 3 and all(
        len(v) == 6 and (v[0] & 3) == 2 for v in values.values()
    ), "Require three distinct local unicast addresses")
    # Cross-check against the upstream complete tree, not only its helper.
    model = check_interrupts.nodes(api["build_adt"](
        api["DEFAULT_SPEC"], mac_seed=seed,
        root_image_sha256=bytes.fromhex(geometry["root_image_sha256"]),
        root_window=struct.pack("<QQI", geometry["root_absolute_byte_start"],
                                geometry["root_bytes"], geometry["root_mdev_index"]),
    ), ref)
    require(all(model["/chosen"][k] == v for k, v in values.items()),
            "Network properties differ from pinned K80 handoff")
    return values


def receipt(ref, geometry):
    return {
        "mode": "nx721j-local-development",
        "reference": sources.K80,
        "reference_adt_builder_sha256": sha(ref / "scripts/build-zorn-ios26-adt.py"),
        "reference_guide": GUIDE,
        "root_volume_uuid": geometry["root_volume_uuid"],
        "properties": {k: v.hex(":") for k, v in properties(ref, geometry).items()},
        "factory_addresses": False,
        "radio_hardware_enabled": False,
        "hardware_validated": False,
    }
