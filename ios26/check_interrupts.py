"""Validate the direct interrupt providers in the NX721J IOKit tree."""

import runpy
import struct
from pathlib import Path


def nodes(data, ref):
    reader = runpy.run_path(str(Path(ref) / "scripts/build-zorn-ios26-adt.py"))
    tree, end = reader["parse_adt"](data)
    if end != len(data):
        raise ValueError("Extra bytes after ADT")
    result = {}

    def visit(node, parent):
        items, children = node
        props = dict(items)
        name = props["name"].rstrip(b"\0").decode("ascii")
        path = parent + "/" + name if parent is not None else ""
        if path in result or len(props) != len(items):
            raise ValueError("Duplicate ADT node or property")
        result[path] = props
        for c in children:
            visit(c, path)

    visit(tree, None)
    return result


def check(data, ref):
    tree = nodes(data, ref)
    gic = "/arm-io/gic"
    providers = {}
    for path, p in tree.items():
        if "AAPL,phandle" in p:
            ph = p["AAPL,phandle"]
            if len(ph) != 4 or ph == bytes(4) or ph in providers:
                raise ValueError("Invalid or duplicate AAPL,phandle")
            providers[ph] = path
    controller = tree.get(gic, {})
    if (
        controller.get("interrupt-controller") != b""
        or controller.get("#interrupt-cells") != struct.pack("<I", 3)
        or "interrupts" in controller
        or "interrupt-parent" in controller
    ):
        raise ValueError("Require a root GIC with three cells, no cascade")
    result = {}
    for path, p in tree.items():
        if "interrupts" not in p:
            continue
        if providers.get(p.get("interrupt-parent")) != gic:
            raise ValueError("Missing direct GIC parent at " + path)
        if not p["interrupts"] or len(p["interrupts"]) % 12:
            raise ValueError("Invalid GIC specifier length at " + path)
        result[path] = len(p["interrupts"]) // 12
    if result != {"/arm-io/timer": 4, "/arm-io/ufshc": 1, "/arm-io/gpu": 1, "/arm-io/gmu": 2}:
        raise ValueError("Unexpected NX721J interrupt consumers")
    return result
