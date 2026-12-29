"""Negative tests for updated 23G90 boot handoff. Work only on in-memory fixtures."""

import copy
import hashlib
import runpy
import sys
from pathlib import Path

import trial26 as trial


def expect_rejection(f, *args):
    try:
        f(*args)
    except ValueError:
        return
    raise AssertionError(f"Invalid fixture passed {f.__name__}")


def main(base):
    ref = base / "references/UniXNU-zorn"
    lab = base / ".local-build/nx26"
    original = (lab / "bound-root/kernel.macho.adt").read_bytes()
    g = trial.read(lab / "bound-root/device-geometry.json")
    props = trial.verified_properties(ref, lab, original)
    raw = trial.trial_tree(ref, g, props)
    api = runpy.run_path(str(ref / "scripts/build-zorn-ios26-adt.py"))

    def digest(x):
        return hashlib.sha256(x).hexdigest()

    trial.validate_tree(ref, raw, original, digest(raw), props)
    expect_rejection(trial.validate_tree, ref, original, original, digest(original), props)
    expect_rejection(trial.validate_tree, ref, raw, original, digest(original), props)

    def encode(n):
        return api["encode_node"](n[0], [encode(c) for c in n[1]])

    for name, length in (
        ("houji,pac-entropy", 0),
        ("houji,pac-entropy", 79),
        ("houji,pac-entropy", 80),
        ("random-seed", 256),
        ("zorn26,root-image-sha256", 32),
        ("zorn26,root-window", 20),
        ("darwinboot-memory-size", 8),
        ("zorn,ddr-device-type", 4),
    ):
        tree, end = api["parse_adt"](raw)
        assert end == len(raw)
        fields = api["find_node"](tree, "/chosen")[0]
        (idx,) = [i for i, (key, _) in enumerate(fields) if name == key]
        fields[idx] = (name, bytes(length))
        wrong = encode(tree)
        expect_rejection(trial.validate_tree, ref, wrong, original, digest(wrong), props)
    print(
        "PASS missing, stale, malformed or blank trial data, modified root, size, window and DDR all refused"
    )
    menu = {
        "boot": {
            "timeout": 0,
            "default": "xnu",
            "connect_all": False,
            "on_return": "reset",
            "return_timeout": 8,
        },
        "entry": [{"id": "xnu", "title": trial.title("R3"), "args": trial.package26.ARGS, "type": "xnu"}],
    }
    assert menu["entry"][0]["args"].split().count("launchd_unsecure_cache=1") == 1
    baseline_args = trial.normal_boot_args(menu["entry"][0]["args"])
    assert "launchd_unsecure_cache" not in baseline_args
    assert trial.normal_boot_args(baseline_args) == baseline_args
    sector = bytes(0x180) + trial.MODE1 + bytes(112)
    trial.validate_menu(menu, sector, sector)
    r4 = copy.deepcopy(menu)
    r4["entry"][0]["title"] = trial.title("R4")
    trial.validate_menu(r4, sector, sector, "R4")
    expect_rejection(trial.validate_menu, menu, sector, sector, "R4")
    expect_rejection(trial.validate_menu, r4, sector, sector, "R3")
    r5 = copy.deepcopy(menu)
    r5["entry"][0]["title"] = trial.title("R5")
    trial.validate_menu(r5, sector, sector, "R5")
    expect_rejection(trial.validate_menu, r5, sector, sector, "R4")
    expect_rejection(trial.validate_menu, r4, sector, sector, "R5")
    for key, value in [
        ("on_return", "menu"),
        ("return_timeout", 0),
        ("connect_all", True),
        ("timeout", -1),
    ]:
        bad = copy.deepcopy(menu)
        bad["boot"][key] = value
        expect_rejection(trial.validate_menu, bad, sector, sector)
    for bad in [bytes(512), sector[:0x190] + b"ZORNTPWR" + bytes(104), sector[:0x188] + bytes(120)]:
        expect_rejection(trial.validate_menu, menu, bad, sector)
        expect_rejection(trial.validate_menu, menu, sector, bad)
    print(
        "PASS wrong reset policy, timing, primary/backup watchdog and foreign touch power markers refused"
    )


if __name__ == "__main__":
    main(Path(sys.argv[1]))
