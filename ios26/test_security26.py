"""Offline tests for the actual 23G90 board, without booting the device."""

import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import native_layout26 as layouts
import native_trust26 as runtime
import security26 as sc

BASE = Path(__file__).resolve().parents[3]
LAB = BASE / ".local-build/nx26"
SRC = Path(__file__).parent
FIRMWARE = LAB / "r9b/final"
sys.path.insert(0, str(LAB / "UniXNU/kits/XnuPrelink"))


class Preflight(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from kc_image import Image

        lock = json.loads(
            (BASE / "Z60U-output/NX721J-iOS26.6.2/checks/ipsw-lock.json").read_bytes()
        )
        cls.cache = Image(sc.original(LAB, lock))
        cls.native = Image((FIRMWARE / "progress/linked/kernel.macho").read_bytes())
        cls.closure, cls.info = sc.dependencies(cls.cache)

    def test_donor(self):
        self.assertEqual(self.info["executable_entries"], 11)
        self.assertEqual(len(self.closure), 18)
        self.assertEqual(self.info["provider"]["IOResourceMatch"], "IOBSD")
        with self.assertRaises(ValueError):
            sc.original(
                LAB,
                {
                    "components": {"KernelCache": {}},
                    "build": "23F84",
                    "product": "iPhone18,1",
                    "device_class": "v53ap",
                },
            )

    def test_invalid_lengths(self):
        for data in [
            b"",
            b"\x04\xff",
            b"\x04\x02x",
            b"\x04\x80",
            b"\x04\x81\x01x",
            b"\x04\x82\x00\x80",
        ]:
            with self.subTest(data=data), self.assertRaises(ValueError):
                sc.read_item(data, 0, 4)
        self.assertEqual(sc.read_item(b"\x04\x01a", 0, 4), (b"a", 3))

    def test_layout(self):
        from fileset_layout import Layout

        with self.assertRaisesRegex(ValueError, "__PRELINK_TEXT"):
            Layout(self.cache, self.native, self.closure, page_size=16384)
        plan = layouts.native_layout(self.cache, self.native, self.closure)
        self.assertEqual(len(plan.retained_code), 11)
        self.assertLess(plan.size, 254 << 20)
        self.assertLessEqual(len(plan.roots), 64)
        self.assertEqual(plan.placements["__TEXT"], plan.native.base + 0x8000)
        self.assertTrue(
            all((x["va"] | x["size"]) % 16384 == 0 for x in plan.roots.values())
        )
        self.assertTrue(
            all(
                not (maximum & 2 and maximum & 4)
                for maximum, _ in plan.protection.values()
            )
        )
        result = layouts.check_relocations(plan)
        self.assertEqual(result["total_pointers"], 128177)
        self.assertEqual(result["authenticated_pointers"], 44053)
        plan.placements["__DATA"] = plan.placements["__TEXT"]
        with self.assertRaises(ValueError):
            plan.validate()

    def test_startup(self):
        orig = LAB / "kernel/xnu-src/osfmk/kern/startup.c"
        patch = LAB / "UniXNU/patches/xnu/native-trust-cache-runtime.patch"
        with self.assertRaises(ValueError):
            runtime.patched_startup(
                orig.read_text().replace("load_static_trust_cache();", ""),
                patch.read_text(),
            )
        with self.assertRaises(ValueError):
            runtime.patched_startup(orig.read_text(), "")
        with tempfile.TemporaryDirectory() as folder:
            a, b = [runtime.compile_startup(LAB, Path(folder) / d) for d in ("a", "b")]
            self.assertEqual(a, b)
            self.assertEqual(a["new_imports"], sorted("_" + f for f in runtime.CALLS))
            self.assertFalse(a["bootable"])

    def test_cache_and_loader(self):
        image = FIRMWARE / "progress/linked/kernel.macho"
        self.assertEqual(hashlib.sha256(image.read_bytes()).hexdigest(), sc.KERNEL)
        with tempfile.TemporaryDirectory() as folder:
            exe = Path(folder) / "test"
            driver = FIRMWARE / "core/drivers/DarwinBoot/DarwinBootPkg/Driver"
            subprocess.run(
                [
                    "xcrun",
                    "--sdk",
                    "macosx",
                    "clang",
                    "-O2",
                    "-Wall",
                    "-Werror",
                    "-fsanitize=address,undefined",
                    "-I",
                    driver,
                    SRC / "test_native_trust26.c",
                    "-o",
                    exe,
                ],
                check=True,
            )
            subprocess.run([exe, image], check=True)
        self.assertEqual(hashlib.sha256(image.read_bytes()).hexdigest(), sc.KERNEL)


if __name__ == "__main__":
    unittest.main(verbosity=2)
