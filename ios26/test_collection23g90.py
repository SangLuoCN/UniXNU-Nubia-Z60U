"""Recheck 23G90 component headers, loader negatives and cross-component ABI accounting."""

import sys
import tempfile
import unittest
from pathlib import Path
from typing import ClassVar

import abi26
import collection23g90 as co
import native_target26 as t

LAB = Path(__file__).resolve().parents[3] / ".local-build/nx26"
KIT = LAB / "r11/official/kits/XnuPrelink"
sys.path.insert(0, str(KIT))
WORK = Path(sys.argv.pop(1)).resolve()


class Collection(unittest.TestCase):
    def test_header_replay(self):
        with tempfile.TemporaryDirectory(dir=LAB / "r11") as d:
            p = Path(d)
            (p / "native-link").symlink_to(
                WORK / "native-link", target_is_directory=True
            )
            replay = t.placement(LAB, p)
            self.assertEqual(replay, t.load(WORK / "placement.json"))
            desc = replay["descriptor_check"]
            self.assertEqual(len(desc["members"]), 12)
            self.assertEqual(desc["negatives"], 22)
            self.assertTrue(desc["accepted"] and desc["header_only"])
            self.assertFalse(desc["executable_emitted"] or desc["chains_tested"])
            self.assertEqual(desc["members"][t.sc.AMFI]["uuid"], replay["amfi_uuid"])

    def test_ambiguous_region(self):
        class Plan:
            roots: ClassVar[dict] = {
                "a": {"va": 10, "size": 20},
                "b": {"va": 20, "size": 30},
            }

        for a, n in [(20, 3), (29, 1), (10, 0), (0, 10), (45, 6)]:
            with self.assertRaises(ValueError):
                co.segment_owner(Plan, a, n)
        self.assertEqual(co.segment_owner(Plan, 30, 20), Plan.roots["b"])

    def test_protection_scope(self):
        import struct

        class Plan:
            prefix = 16384
            roots: ClassVar[dict] = {
                "a": {
                    "va": 16384,
                    "name": "__DATA_CONST",
                    "size": 16384,
                    "fileoff": 16384,
                    "filesize": 16384,
                }
            }
            protection: ClassVar[dict] = {"__DATA_CONST": (1, 1)}

        seg = {
            "va": 16384,
            "name": "__DATA_CONST",
            "size": 128,
            "fileoff": 0,
            "filesize": 128,
        }
        for prot in [(5, 5), (7, 3), (3, 1), (1, 3)]:
            b = bytearray(72)
            struct.pack_into("<II", b, 56, *prot)
            with self.assertRaises(ValueError):
                co.place_segment(Plan, seg, b, False)
        b = bytearray(72)
        struct.pack_into("<II", b, 56, 3, 3)
        self.assertTrue(co.place_segment(Plan, seg, b, False))
        self.assertEqual(struct.unpack_from("<II", b, 56), (1, 1))

    def test_accounting(self):
        class Original:
            def function_starts(self):
                return [1, 2]

            def section(self, addr):
                return {"name": "data"}

        counts = {"a": {1: 1, 2: 3, 3: 4}, "b": {2: 7, 4: 10}}
        r = abi26.unresolved_summary(Original(), counts, {1})
        self.assertEqual(
            (r["unique_targets"], r["component_targets"], r["total_sites"]), (3, 4, 24)
        )
        self.assertEqual(r["kinds"], {"data": 2, "function_entry": 1})
        self.assertEqual(r["shared_targets"], 1)
        with self.assertRaises(ValueError):
            abi26.unresolved_summary(Original(), {"a": {1: -1}}, set())

    def test_real_import_counts(self):
        record = t.load(WORK / "native-scan.json")
        status = t.load(WORK / "status.json")
        r = record["remaining"]
        self.assertEqual(status["remaining"], r)
        after = record["after_verified_blocks"]
        for name, row in after.items():
            self.assertEqual(
                row["unmatched"],
                sum(x["targets"] for x in r["groups"] if name in x["users"]),
            )
        self.assertEqual(
            sum(x["unmatched_sites"] for x in after.values()), r["total_sites"]
        )
        self.assertEqual(sum(r["kinds"].values()), r["unique_targets"])
        self.assertFalse(status["bootable"] or status["boot_image_generated"])
        self.assertTrue(status["headers_verified"])
        self.assertFalse(status["platform_initializer_qualified"])

    def test_external_build_requires_mount(self):
        with tempfile.TemporaryDirectory() as d:
            base = Path(d).resolve()
            with self.assertRaises(ValueError):
                t.external_workspace(base)
            (base / "volume").mkdir()
            with self.assertRaises(ValueError):
                t.external_workspace(base)
            self.assertEqual(list((base / "volume").iterdir()), [])

    def test_ambiguous_exports(self):
        import exports23g90 as x

        for proposed in ({1: 8}, {2: 7}, {2: 3, 4: 3}):
            with self.assertRaises(ValueError):
                x.check_overlap(proposed, {1: 7})
        self.assertEqual(x.check_overlap({1: 7, 2: 8}, {1: 7}), 1)

    def test_independent_replay(self):
        import exports23g90 as x

        verified = t.load(WORK / "cross-check.json")
        self.assertEqual(verified["exact_kernelcache_sha256"], t.sc.KC)
        self.assertEqual(verified["table_sha256"], x.SHA)
        self.assertEqual(
            verified["replay"]["kit_accepted"], verified["additional_targets"]
        )
        self.assertEqual(verified["replay"]["prior_binding_disagreements"], 0)
        self.assertEqual(
            verified["before"]["total_sites"] - verified["final"]["total_sites"],
            sum(r["sites"] for r in verified["evidence"]),
        )
        self.assertEqual(
            verified["before"]["unique_targets"] - verified["final"]["unique_targets"],
            len(verified["evidence"]),
        )
        self.assertEqual(
            verified["final"], t.load(WORK / "native-scan.json")["remaining"]
        )
        self.assertFalse(verified["link_applied"])

    def test_donor_uuid(self):
        from kc_image import Image

        cache = Image(t.sc.original(LAB, t.inputs.LOCK))
        record = t.load(WORK / "placement.json")
        for name in (co.KERNEL, t.sc.AMFI):
            member = Image(cache.data, cache.entries[name][1])
            expected = (
                record["kernel_uuid"] if name == co.KERNEL else record["amfi_uuid"]
            )
            self.assertEqual(co.getid(member), expected)
            self.assertEqual(len(member.symbols()), 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
