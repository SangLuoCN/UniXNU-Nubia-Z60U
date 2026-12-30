"""Check the K80 network handoff and strict rejection of changed ADT fields."""

import hashlib
import runpy
import sys
from pathlib import Path

import check_interrupts
import network_identity26
import trial26
from test_trial_inputs26 import expect_rejection


def main(base):
    ref = base / "references/UniXNU-zorn"
    lab = base / ".local-build/nx26"
    geometry = trial26.read(lab / "bound-root/device-geometry.json")
    old = (lab / "bound-root/kernel.macho.adt").read_bytes()
    baseline_props = trial26.verified_properties(ref, lab, old)
    props = trial26.verified_properties(ref, lab, old, network_identity=True)
    addresses = network_identity26.properties(ref, geometry)
    assert addresses == network_identity26.properties(ref, geometry)
    alternative = dict(geometry, root_volume_uuid="different-installation")
    assert set(addresses.values()).isdisjoint(network_identity26.properties(ref, alternative).values())
    for role, value in addresses.items():
        assert len(value) == 6 and value[0] & 3 == 2
        assert value == props["/chosen"].pop(role)
    assert props == baseline_props
    props = trial26.verified_properties(ref, lab, old, network_identity=True)
    raw = trial26.trial_tree(ref, geometry, props)
    digest = lambda data: hashlib.sha256(data).hexdigest()
    trial26.validate_tree(ref, raw, old, digest(raw), props)
    expect_rejection(trial26.validate_tree, ref, raw, old, digest(raw), baseline_props)
    nodes = check_interrupts.nodes(raw, ref)
    assert all(nodes["/chosen"][key] == value for key, value in addresses.items())
    api = runpy.run_path(str(ref / "scripts/build-zorn-ios26-adt.py"))

    def encode(n):
        return api["encode_node"](n[0], [encode(c) for c in n[1]])

    for field in addresses:
        for invalid in (None, bytes(6), bytes(5), bytes.fromhex("ffffffffffff")):
            tree, _ = api["parse_adt"](raw)
            fields = api["find_node"](tree, "/chosen")[0]
            index, = [i for i, (key, _) in enumerate(fields) if key == field]
            if invalid is None:
                fields.pop(index)
            else:
                fields[index] = (field, invalid)
            wrong = encode(tree)
            expect_rejection(trial26.validate_tree, ref, wrong, old, digest(wrong), props)
    print("PASS K80 handoff, NX721J local unicast identity, stable addresses, all other ADT fields unchanged; missing/changed MAC rejected")


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
