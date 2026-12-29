"""Board-specific 16 KiB fileset planning. Never emits a bootable collection."""

import struct
from types import SimpleNamespace

from native_trust26 import check

PAGE = 16384


def page(n):
    return (n + PAGE - 1) & -PAGE


def native_layout(cache, native, closure):
    """Preserve all donor-relative segment distances, including the gaps used by dependencies.

    Keep the collection header at XNU's link base. Place the large R and R-constant
    regions between it and the original modules, then reserve dedicated regions
    for RX, writable and linker content. No native code goes in kext free space.
    """
    from fileset_layout import Layout
    from kc_image import Image

    class Plan(Layout):
        def __init__(self):
            self.page_size = PAGE
            self.cache = SimpleNamespace(base=native.base)
            self.native = native
            self.occupied, self.retained_code = [], []
            self.placements, self.mapped, self.roots = {}, {}, {}
            self.cursor = 0
            self.protection = {}
            self.reserve_image()

        def insert(self, label, source, s, at):
            size = s["size"]
            check(
                label not in self.roots and size > 0 and not (at % PAGE or size % PAGE),
                "duplicate, empty or unaligned region " + label,
            )
            maximum, initial = struct.unpack_from(
                "<II", source.data, s["command_offset"] + 56
            )
            check(
                initial & ~maximum == 0 and (maximum & 6) != 6,
                "invalid memory protection",
            )
            check(
                s["filesize"] <= size
                and s["fileoff"] + s["filesize"] <= len(source.data),
                "bad region",
            )
            self.roots[label] = dict(s, name=label, va=at, fileoff=at - native.base)
            self.protection[label] = [maximum, initial]
            self.cursor = max(self.cursor, at + size - native.base)

        def place(self, name):
            s = self.segment(name)
            at = native.base + page(self.cursor)
            self.reserve(name, at)
            if s["size"]:
                self.insert("NX" + name, native, s, at)

        def reserve_image(self):
            check(
                len({s["name"] for s in native.segments}) == len(native.segments),
                "duplicate section group",
            )
            root = cache.segments[0]
            check(
                root["name"] == "__TEXT"
                and root["fileoff"] == 0
                and root["va"] == cache.base,
                "unexpected fileset header",
            )
            self.insert("__TEXT", cache, root, native.base)
            for name in ("__TEXT", "__DATA_CONST", "__LASTDATA_CONST"):
                self.place(name)
            self.prefix = page(self.cursor) - root["size"]
            delta = native.base + self.prefix - cache.base
            for s in cache.segments[1:]:
                check(s["va"] - cache.base == s["fileoff"], "nonlinear donor file")
                self.insert(s["name"], cache, s, s["va"] + delta)
            for name in sorted(closure & cache.entries.keys()):
                member = Image(cache.data, cache.entries[name][1])
                for s in member.segments:
                    if not s["size"] or s["name"] == "__LINKEDIT":
                        continue
                    a, z = s["va"] + delta, s["va"] + delta + s["size"]
                    check(
                        sum(
                            x["va"] <= a and z <= x["va"] + x["size"]
                            for x in self.roots.values()
                            if x["name"] not in ("__TEXT",)
                            and not x["name"].startswith("NX")
                        )
                        == 1,
                        "unmapped component " + name,
                    )
                    self.occupied.append((a, z))
                    if s["name"] == "__TEXT_EXEC":
                        self.retained_code.append((a, z, name))
            for name in (
                "__TEXT_EXEC",
                "__KLD",
                "__LAST",
                "__KLDDATA",
                "__DATA",
                "__BOOTDATA",
                "__LINKINFO",
                "__LINKEDIT",
            ):
                self.place(name)
            for s in native.segments:
                if s["name"] not in self.placements:
                    check(not s["size"], "unknown live native segment")
                    self.reserve(
                        s["name"],
                        self.placements["__DATA"]
                        if s["name"] == "__PRELINK_DATA"
                        else self.end("__KLD"),
                    )
            self.size = page(self.cursor)
            check(
                native.base + self.size <= (1 << 64) and self.size < (1 << 30),
                "span overflow",
            )
            check(
                max(e for _, e, _ in self.retained_code)
                <= self.placements["__TEXT_EXEC"],
                "retained code must precede native code",
            )
            check(
                self.size <= 254 << 20 and len(self.roots) <= 64,
                "DarwinBoot size limit",
            )
            self.validate()

    return Plan()


def check_relocations(plan):
    """Exercise the kit's relocation engine on the local native sections only, in RAM."""
    from fileset_layout import relocate_native

    scratch = bytearray(plan.size)
    original = plan.native
    for s in original.segments:
        if not s["filesize"]:
            continue
        at = plan.placements[s["name"]] - original.base
        scratch[at : at + s["filesize"]] = original.data[
            s["fileoff"] : s["fileoff"] + s["filesize"]
        ]
    pointers, counts = relocate_native(scratch, plan)
    old = original.fixups()
    check(
        all(
            any(s["va"] <= address < s["va"] + s["size"] for s in plan.roots.values())
            for address in pointers
        ),
        "fixup site outside plan",
    )
    check(len(pointers) == len(old), "unexpected fixup count")
    for site, pointer in old.items():
        resolved = pointers[plan.translate(site)]
        check(resolved[1:] == pointer[1:], "fixup attributes changed")
        check(
            any(
                s["va"] <= resolved[0] < s["va"] + s["size"]
                for s in plan.roots.values()
            ),
            "fixup target outside plan",
        )
    return {
        "counts": dict(counts),
        "total_pointers": len(pointers),
        "targets_checked": True,
        "authenticated_pointers": sum(bool(p[1]) for p in old.values()),
        "attributes_preserved": True,
    }
