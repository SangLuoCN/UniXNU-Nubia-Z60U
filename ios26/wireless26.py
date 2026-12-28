"""Use the unmodified WCN7850 PCI regulatory section, with no board-id guessing."""

import hashlib
import json
import runpy
import struct
import tempfile
from pathlib import Path

import sources
from firmware26 import require, revision, sha

# linux-firmware 1304566db9cc447ec4192f50e7d4053426b0c295, WCN7850/hw2.0
PINS = {
    "board-2.bin": "8ef5b3efa86d3d36513d2852aaa17f81a8a77374005509825522bd81a8df539b",
    "amss.bin": "5660a1aa3db12716b42c687b0c88ef4f6ac80bd46e42cfe3636ed332d3f6e6ee",
    "m3.bin": "ff40c57556c2fac552ac192c6e2ad59689fd8f50c9f9bcc997d13623c2bcee86",
}
REGDB = "ada3f31b2e57af3e7a9afd3eab7b26a8067a0132cbad3212e02bb3f1f218c459"


def sections(data):
    pos = 0
    while pos < len(data):
        require(len(data) - pos >= 8, "Truncated ath12k IE header")
        kind, size = struct.unpack_from("<II", data, pos)
        pos += 8
        end = pos + size
        following = (end + 3) & ~3
        require(following <= len(data), "Truncated ath12k IE body or padding")
        yield kind, data[pos:end]
        pos = following


def pci_regdb(board):
    require(board.startswith(b"QCA-ATH12K-BOARD\0"), "Unexpected board file")
    candidates = []
    for kind, record in sections(board[20:]):
        if kind != 1:
            continue
        entries = list(sections(record))
        require(
            len(entries) == 2 and entries[0][0] == 0 and entries[1][0] == 1, "Unknown regulatory layout"
        )
        if entries[0][1] == b"bus=pci":
            candidates.append(entries[1][1])
    require(len(candidates) == 1, "Missing or ambiguous PCI regulatory section")
    require(hashlib.sha256(candidates[0]).hexdigest() == REGDB, "Unrecognized PCI regulatory section")
    return candidates[0]


def check(lab):
    folder = lab / "linux-firmware/wifi"
    require(all(sha(folder / n) == s for n, s in PINS.items()), "WCN7850 input pin")
    board = (folder / "board-2.bin").read_bytes()
    data = pci_regdb(board)
    for invalid in [
        board[:-1],
        board[:20],
        board + board[20:],
        board.replace(data, bytes(len(data))),
        board.replace(b"bus=pci", b"bus=usb"),
    ]:
        try:
            pci_regdb(invalid)
        except ValueError:
            continue
        raise RuntimeError("Invalid board data accepted")
    print("PASS pinned WCN7850 inputs, unique PCI regulatory IE, malformed and foreign records rejected")
    return data


def build(ref, lab):
    require(revision(ref) == sources.K80, "Wrong K80 pin")
    module = lab / "Ath12kWifi"
    linux = module / "deps/linux"
    require(revision(linux) == "458c6079fc1d41d564c37679c8ace02cd83ee817", "Linux pin")
    require(
        revision(ref / "drivers/Ath12kWifi") == "61c3fac122ccfdc54c4adc70eae93c545918928c", "Ath12k pin"
    )
    data = check(lab)
    fw = lab / "linux-firmware/wifi"
    (fw / "regdb.bin").write_bytes(data)
    k = runpy.run_path(str(ref / "scripts/build-zorn-ios26-kernel.py"))
    stage = k["stage_wifi"]
    with tempfile.TemporaryDirectory(dir=lab) as tmp:
        root = Path(tmp)
        (root / "drivers").mkdir()
        (root / "drivers/Ath12kWifi").symlink_to(module, target_is_directory=True)
        (root / "scripts").symlink_to(ref / "scripts", target_is_directory=True)
        stage.__globals__["REPO"] = root
        stage(lab / "kernel", k["detect_sdk"](None), [fw], 6)
    # The pinned K80 script has no diagnostic payload. The two markers have
    # identical addresses; this is not another executable or firmware input.
    path = lab / "kernel/ath12k-wifi-objs/ZornWifiFwData.o"
    blob = path.read_bytes()
    for name in [*PINS, "regdb.bin"]:
        require((fw / name).read_bytes() in blob, "Missing embedded data: " + name)
    info = {
        "file": path.name,
        "sha256": sha(path),
        "inputs": PINS,
        "regdb_sha256": REGDB,
        "regdb_bytes": len(data),
        "kind": "WCN7850/hw2.0 bus=pci",
        "hardware_tested": False,
    }
    (lab / "wifi-inputs.json").write_text(json.dumps(info, indent=2) + "\n")
