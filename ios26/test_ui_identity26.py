"""Exercise the full ADT and reject unintended changes in the phone UI profile."""

import copy
import hashlib
import runpy
import struct
import sys
from pathlib import Path

import check_interrupts
import trial26
import ui_identity26
from test_trial_inputs26 import expect_rejection


def main(base):
    ref = base / "references/UniXNU-zorn"
    lab = base / ".local-build/nx26"
    original = (lab / "bound-root/kernel.macho.adt").read_bytes()
    geometry = trial26.read(lab / "bound-root/device-geometry.json")
    props = trial26.verified_properties(ref, lab, original, network_identity=True, ui_identity=True)
    raw = trial26.trial_tree(ref, geometry, props)
    digest = lambda b: hashlib.sha256(b).hexdigest()
    trial26.validate_tree(ref, raw, original, digest(raw), props)
    nodes = check_interrupts.nodes(raw, ref)
    old = check_interrupts.nodes(original, ref)
    assert nodes[""]["model"] == ui_identity26.SYSTEM_MODEL == b"iPhone18,1\0"
    assert nodes[""][ui_identity26.HARDWARE_PROPERTY] == old[""]["model"]
    assert nodes[""]["compatible"] == old[""]["compatible"]
    assert nodes[""]["target-type"] == b"V53\0"
    assert nodes["/buttons"] == ui_identity26.BUTTON_PROPERTIES
    assert nodes["/product"]["artwork-device-subtype"] == struct.pack("<I", 2622)
    assert nodes["/product"]["artwork-display-gamut"] == b"sRGB\0"
    assert nodes["/product"]["model"] == old["/product"]["model"] == b"zte,nx721j\0"
    assert nodes["/product"]["product-name"] == b"Nubia Z60 Ultra\0"
    for path in old:
        if path not in ("", "/chosen", "/product", "/arm-io/ufshc"):
            assert nodes[path] == old[path], path
    # An explicit profile is mandatory; the old profile rejects the new model.
    expect_rejection(trial26.validate_tree, ref, raw, original, digest(raw),
                     trial26.verified_properties(ref, lab, original, network_identity=True))
    api = runpy.run_path(str(ref / "scripts/build-zorn-ios26-adt.py"))

    def encode(n):
        return api["encode_node"](n[0], [encode(c) for c in n[1]])

    for path, key, value in [
        ("/", "model", b"iPad8,1\0"),
        ("/", "model", ui_identity26.HARDWARE_MODEL),
        ("/", ui_identity26.HARDWARE_PROPERTY, b"Redmi K80\0"),
        ("/", "compatible", b"V53AP\0iPhone18,1\0"),
        ("/", "target-type", b"D22\0"),
        ("/buttons", "home-button-type", struct.pack("<I", 0)),
        ("/buttons", "button-names", b"hold\0menu\0voldown\0volup\0"),
        ("/product", "artwork-device-subtype", struct.pack("<I", 2436)),
        ("/product", "artwork-display-gamut", b"P3\0"),
        ("/product", "model", b"iPhone18,1\0"),
        ("/arm-io/ufshc", "reg", bytes(len(nodes["/arm-io/ufshc"]["reg"]))),
    ]:
        tree, _ = api["parse_adt"](raw)
        fields = api["find_node"](tree, path)[0]
        idx, = [i for i, (k, _) in enumerate(fields) if k == key]
        fields[idx] = key, value
        wrong = encode(tree)
        expect_rejection(trial26.validate_tree, ref, wrong, original, digest(wrong), props)
    invalid = copy.deepcopy(props)
    invalid["/"]["model"] = b"iPhone10,3\0"
    expect_rejection(trial26.trial_tree, ref, geometry, invalid)
    tree, _ = api["parse_adt"](raw)
    tree[1][:] = [n for n in tree[1] if dict(n[0]).get("name") != b"buttons\0"]
    wrong = encode(tree)
    expect_rejection(trial26.validate_tree, ref, wrong, original, digest(wrong), props)
    for path, key in [("/buttons", "home-button-type"), ("/product", "artwork-device-subtype")]:
        invalid = copy.deepcopy(props)
        del invalid[path][key]
        expect_rejection(trial26.trial_tree, ref, geometry, invalid)
    assert ui_identity26.receipt(ref, lab)["hardware_validated"] is False
    print("PASS complete phone UI/gesture/artwork profile, missing-node and tampered-layout rejection; NX721J hardware/storage preserved")


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
