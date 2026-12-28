# SPDX-License-Identifier: BSD-2-Clause-Patent
# GPT templates copyright (c) 2026 zorn port contributors. See LICENSE.k80.
"""Offline historical NX721J geometry. No device, network or partition access."""

import json
import runpy
import uuid

import sources
from firmware26 import require, revision, sha

B = 4096
G = 1 << 30


def geometry(ref, inputs, root=None):
    require(revision(ref) == sources.K80, "Unexpected K80 revision")
    k = runpy.run_path(str(ref / "scripts/inspect-k80-device-geometry.py"))
    paths = [inputs / (name + ".observed") for name in ("primary", "backup")]
    require(all(p.is_file() and not p.is_symlink() for p in paths), "Regular GPT snapshots required")
    a, b = [p.read_bytes() for p in paths]
    require(len(a) == 6 * B and len(b) == 5 * B, "Unexpected snapshot sizes")
    p = k["parse_gpt_header"](a[B : 2 * B])
    q = k["parse_gpt_header"](b[-B:])
    t = k["parse_gpt_entries"](a[2 * B :], p)
    u = k["parse_gpt_entries"](b[:-B], q)
    require(t == u and a[2 * B : 3 * B] == b[:B], "Mismatched partition tables")
    for key in (
        "entry_count",
        "entry_size",
        "first_usable_lba",
        "last_usable_lba",
        "disk_guid",
        "entries_crc",
    ):
        require(p[key] == q[key], key)
    require(
        p["current_lba"] == q["backup_lba"] == 1
        and p["backup_lba"] == q["current_lba"]
        and p["entries_lba"] == 2
        and q["entries_lba"] == q["current_lba"] - 4
        and p["entry_count"] == 32
        and p["first_usable_lba"] == 6
        and p["last_usable_lba"] == q["entries_lba"] - 1,
        "Unexpected NX721J GPT geometry",
    )
    x = k["find_and_validate_partition"](p, t, q, u, "unixnu")
    require(
        x["index"] == 12
        and x["type_guid"].lower() == k["DEFAULT_LINUX_FS_TYPE_GUID"]
        and uuid.UUID(x["unique_guid"]).int,
        "Unexpected sda13 identity",
    )
    for e in t:
        require(
            p["first_usable_lba"] <= e["first_lba"] <= e["last_lba"] <= p["last_usable_lba"],
            "Outside usable area",
        )
    for name, snapshot in zip(("primary", "backup"), (a, b)):
        require(
            snapshot == (inputs / "plan64" / ("gpt-" + name + ".after")).read_bytes(),
            "Snapshot differs from saved plan",
        )
    plan = json.loads((inputs / "plan64/plan.json").read_text())
    require(
        plan["identity"]["sector"] == B
        and plan["identity"]["total_bytes"] == (q["current_lba"] + 1) * B
        and plan["layout"]["unixnu_start"] == x["first_lba"]
        and plan["layout"]["unixnu_end"] == x["last_lba"],
        "Historical plan mismatch",
    )
    info = None
    if root is not None:
        require(
            root.is_file() and not root.is_symlink() and root.stat().st_size == 32 * G,
            "32 GiB root required",
        )
        info = k["inspect_hfsx_root"](root)
        receipt = json.loads((root.parent / "root-manifest.json").read_text())
        require(all(receipt.get(key) == value for key, value in info.items()), "Root receipt mismatch")
    g = k["build_geometry"](
        sda_total_lbas=q["current_lba"] + 1,
        backup_header_lba=q["current_lba"],
        backup_entries_lba=q["entries_lba"],
        gpt_entry_count=p["entry_count"],
        unixnu_first_lba=x["first_lba"],
        unixnu_last_lba=x["last_lba"],
        unixnu_type_guid=x["type_guid"],
        unixnu_unique_guid=x["unique_guid"],
        root_info=info,
        source_kind="NX721J archived GPT, no live media check",
    )
    if not info:
        # K80 supplies its own historical digest/UUID when called without a root.
        for key in ("root_volume_uuid", "root_image_sha256", "root_hfs_volume_id_hex"):
            del g[key]
    start = g["root_relative_byte_start"]
    data = g["persistent_data_relative_lba"] * B
    require(
        g["unixnu_partition_bytes"] == 64 * G
        and g["root_bytes"] == 32 * G
        and start % B == 0
        and 24 * G <= start
        and start + 32 * G <= data
        and data == 59 * G
        and data + 4 * G + 33 * B <= 64 * G,
        "Overlap or invalid Data window",
    )
    g["snapshot_sha256"] = [sha(path) for path in paths]
    g["root_bound"] = bool(info)
    g["hardware_tested"] = False
    g["log_allowed"] = False
    g["data_blocks_including_metadata"] = 4 * G // B + 33
    return g


def gpt_headers(gen_dir, g):
    # GPT subset of kerrinz/UniXNU-zorn scripts/build-zorn-ios26-kernel.py
    # 87a1a27, BSD-2-Clause-Patent. Root fields deliberately unavailable here.
    gen_dir.mkdir(exist_ok=True, parents=True)
    first_lba, last_lba = g["unixnu_first_lba"], g["unixnu_last_lba"]
    type_bytes = uuid.UUID(g["unixnu_type_guid"]).bytes_le
    uniq_bytes = uuid.UUID(g["unixnu_unique_guid"]).bytes_le
    entry_count = g["gpt_entry_count"]
    bkp_hdr_lba, bkp_ent_lba = g["backup_header_lba"], g["backup_entries_lba"]
    log_rel_lba = g["log_relative_lba"]

    def _fmt_u8_array(data):
        return ",".join(f"0x{b:x}" for b in data)

    (gen_dir / "ZornUnixnu64.h").write_text(
        "// SPDX-License-Identifier: BSD-2-Clause-Patent\n"
        "// Auto-generated from --device-geometry. Do not commit.\n"
        "#pragma once\n"
        "#include <stdint.h>\n"
        f"static constexpr uint64_t kZornUnixnuFirst = {first_lba}ULL;\n"
        f"static constexpr uint64_t kZornUnixnuLast = {last_lba}ULL;\n"
        "static inline uint64_t zornUnixnuLe64(const uint8_t *p)\n"
        "{\n"
        "    uint64_t value = 0;\n"
        "    for (unsigned i = 0; i < 8; ++i) value |= uint64_t(p[i]) << (i * 8);\n"
        "    return value;\n"
        "}\n"
        "static inline const uint8_t *zornUnixnu64Entry(const uint8_t *entries,\n"
        "    uint32_t count, uint32_t size)\n"
        "{\n"
        "    if (!entries || !count || count > 256 || size != 128) return nullptr;\n"
        f"    const uint8_t type[16] = {{{_fmt_u8_array(type_bytes)}}};\n"
        f"    const uint8_t guid[16] = {{{_fmt_u8_array(uniq_bytes)}}};\n"
        '    const char name[] = "unixnu";\n'
        "    const uint8_t *found = nullptr;\n"
        "    for (uint32_t index = 0; index < count; ++index) {\n"
        "        const uint8_t *entry = entries + index * size;\n"
        "        bool match = true;\n"
        "        for (unsigned i = 0; i < sizeof(name); ++i)\n"
        "            if (entry[56 + 2*i] != uint8_t(name[i]) || entry[57 + 2*i]) match = false;\n"
        "        if (!match) continue;\n"
        "        if (found) return nullptr;\n"
        "        for (unsigned i = 0; i < 16; ++i)\n"
        "            if (entry[i] != type[i] || entry[16+i] != guid[i]) return nullptr;\n"
        "        if (zornUnixnuLe64(entry + 32) != kZornUnixnuFirst ||\n"
        "            zornUnixnuLe64(entry + 40) != kZornUnixnuLast ||\n"
        "            zornUnixnuLe64(entry + 48) != 0) return nullptr;\n"
        "        found = entry;\n"
        "    }\n"
        "    return found;\n"
        "}\n"
    )

    (gen_dir / "ZornPlatformGptPins26.h").write_text(
        "// SPDX-License-Identifier: BSD-2-Clause-Patent\n"
        "// Auto-generated from --device-geometry. Do not commit.\n"
        "#pragma once\n"
        "#include <libkern/crc.h>\n"
        "#include <stdint.h>\n"
        "#include <string.h>\n"
        '#include "ZornUnixnu64.h"\n\n'
        "namespace ZornPlatformGpt26 {\n"
        f"static constexpr uint32_t LogLba = uint32_t(kZornUnixnuFirst + {log_rel_lba}ULL);\n"
        f"static constexpr uint32_t BackupHeaderLba = {bkp_hdr_lba}U;\n"
        f"static constexpr uint32_t BackupEntriesLba = {bkp_ent_lba}U;\n"
        "static_assert(LogLba > kZornUnixnuFirst && LogLba < kZornUnixnuFirst + 4194304 &&\n"
        '              LogLba <= kZornUnixnuLast, "Original log block must remain outside Data");\n\n'
        "static inline uint32_t little32(const uint8_t *value)\n"
        "{\n"
        "    return uint32_t(value[0]) | uint32_t(value[1]) << 8 |\n"
        "           uint32_t(value[2]) << 16 | uint32_t(value[3]) << 24;\n"
        "}\n\n"
        "static inline bool validLogPartition(const uint8_t *header, const uint8_t *entries,\n"
        "                                     uint64_t selfLba, uint64_t peerLba, uint64_t entriesLba)\n"
        "{\n"
        f"    constexpr unsigned Count = {entry_count}, EntryBytes = 128, HeaderBytes = 92;\n"
        '    if (!header || !entries || memcmp(header, "EFI PART", 8) ||\n'
        "        little32(header + 8) != 0x10000 || little32(header + 12) != HeaderBytes ||\n"
        "        little32(header + 20) || zornUnixnuLe64(header + 24) != selfLba ||\n"
        "        zornUnixnuLe64(header + 32) != peerLba || zornUnixnuLe64(header + 72) != entriesLba ||\n"
        "        little32(header + 80) != Count || little32(header + 84) != EntryBytes)\n"
        "        return false;\n"
        "    const uint64_t first = zornUnixnuLe64(header + 40), last = zornUnixnuLe64(header + 48);\n"
        "    if (first < 6 || first > kZornUnixnuFirst || last < kZornUnixnuLast || last >= BackupEntriesLba)\n"
        "        return false;\n"
        "    const uint32_t zero = 0;\n"
        "    uint32_t checksum = crc32(0, header, 16);\n"
        "    checksum = crc32(checksum, &zero, sizeof(zero));\n"
        "    checksum = crc32(checksum, header + 20, HeaderBytes - 20);\n"
        "    if (checksum != little32(header + 16) ||\n"
        "        crc32(0, entries, Count * EntryBytes) != little32(header + 88))\n"
        "        return false;\n"
        "    const uint8_t *unixnu = zornUnixnu64Entry(entries, Count, EntryBytes);\n"
        "    if (!unixnu) return false;\n"
        "    constexpr uint8_t EmptyType[16] = {};\n"
        "    for (unsigned i = 0; i != Count; ++i) {\n"
        "        const uint8_t *entry = entries + i * EntryBytes;\n"
        "        if (entry == unixnu || !memcmp(entry, EmptyType, sizeof(EmptyType))) continue;\n"
        "        const uint64_t begin = zornUnixnuLe64(entry + 32), end = zornUnixnuLe64(entry + 40);\n"
        "        if (begin < first || end > last || begin > end ||\n"
        "            (begin <= kZornUnixnuLast && end >= kZornUnixnuFirst) ||\n"
        "            !memcmp(entry + 16, unixnu + 16, 16))\n"
        "            return false;\n"
        "    }\n"
        "    return true;\n"
        "}\n\n"
        "static inline bool primary(const uint8_t *header, const uint8_t *entries)\n"
        "{\n"
        "    return validLogPartition(header, entries, 1, BackupHeaderLba, 2);\n"
        "}\n\n"
        "static inline bool backup(const uint8_t *header, const uint8_t *entries)\n"
        "{\n"
        "    return validLogPartition(header, entries, BackupHeaderLba, 1, BackupEntriesLba);\n"
        "}\n"
        "}\n"
    )
