"""Run host-only regression checks without an ADB or Fastboot connection."""

import json
import subprocess
import tempfile
import unittest
from pathlib import Path

import early_security26
import fileset26
import security26
import test_fileset26

HERE = Path(__file__).resolve().parent
BASE = HERE.parents[2]
LAB = BASE / ".local-build/nx26"
WORK = LAB / "r10/integration"
ARCHIVE = BASE / "Z60U-output/NX721J-23G90-R10-integration"
DRIVER = WORK / "fw/core/drivers/DarwinBoot/DarwinBootPkg/Driver"


class Stage(unittest.TestCase):
    def test_lifecycle(self):
        with tempfile.TemporaryDirectory() as t:
            exe = Path(t) / "test"
            subprocess.run(
                [
                    "xcrun",
                    "clang",
                    "-O2",
                    "-Wall",
                    "-Wextra",
                    "-Werror",
                    "-fsanitize=address,undefined",
                    HERE / "test_native_stage26.c",
                    "-o",
                    exe,
                ],
                check=True,
            )
            subprocess.run([exe], check=True)

    def test_early_objects(self):
        receipt = json.loads((WORK / "native-link/native-objects.json").read_bytes())
        with tempfile.TemporaryDirectory(dir=WORK) as t:
            sample = early_security26.build(BASE, Path(t))
            self.assertEqual(sample, receipt)
        listing = (WORK / "native-link/audit-filelist.txt").read_text().splitlines()
        self.assertFalse(any(row.endswith("/miniamfi.o") for row in listing))
        for name in ["mac_base.o", "startup.o", "bootstrap.cpo", "kern_minimac.o"]:
            self.assertEqual(sum(row.endswith("/" + name) for row in listing), 1)

    def test_source_scope(self):
        code = (LAB / "kernel/xnu-src/libsa/bootstrap.cpp").read_text()

        def rest(s):
            return s[
                s.index("void\nKLDBootstrap::loadSecurityExtensions(void)") :
            ].split("finish:", 1)[-1]

        transformed = early_security26.bootstrap(code)
        self.assertEqual(rest(transformed), rest(code))
        self.assertIn("OSKext::loadKextWithIdentifier", transformed)
        with self.assertRaises(ValueError):
            early_security26.bootstrap(code.replace("/* allowDefer */ false", "true"))
        self.assertIn(
            "nx26_require_security();\n\tmac_late = 1;",
            early_security26.mac(
                (LAB / "kernel/xnu-src/security/mac_base.c").read_text()
            ),
        )

    def test_firmware(self):
        # Compile the exact headers present in the UEFI build.
        with tempfile.TemporaryDirectory() as t:
            import shutil

            copy = Path(t) / "driver"
            origin = LAB / "r9b/final/core/drivers/DarwinBoot/DarwinBootPkg/Driver"
            shutil.copytree(origin, copy)
            fileset26.stage(copy)
            for name in (
                "NX721JFileset26.h",
                "DarwinBootImage.h",
                "DarwinPacFixups.h",
                "DarwinPac.h",
            ):
                self.assertEqual(
                    (copy / name).read_bytes(), (DRIVER / name).read_bytes()
                )
            with self.assertRaises(ValueError):
                fileset26.stage(copy)
        test_fileset26.test(WORK / "native-link/linked/kernel.macho")

    def test_binding(self):
        control = json.loads((ARCHIVE / "k80-control.json").read_bytes())
        self.assertTrue(control["stock_detached_signature_checked"])
        self.assertTrue(control["r9b_normal_cache_policy"])
        self.assertFalse(control["k80_package_default_normal_cache_policy"])
        self.assertFalse(control["control"]["native_amfi_qualified"])
        self.assertFalse(control["control"]["accepted_as_fix"])
        data = json.loads((ARCHIVE / "accessors.json").read_bytes())
        self.assertEqual(data["unmatched_targets"], 38)
        self.assertEqual(sum(e["sites"] for e in data["new_evidence"]), 10)
        self.assertFalse(data["bootable"])
        self.assertEqual(
            data["host_link_sha256"],
            security26.digest(WORK / "native-link/linked/kernel.macho"),
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
