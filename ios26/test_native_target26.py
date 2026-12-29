"""Test the exact 23G90 host integration without device access."""
import json
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest

import early_security26
import native_target26 as t

LAB = Path(__file__).resolve().parents[3] / ".local-build/nx26"
WORK = Path(sys.argv.pop(1)).resolve()


class NativeTarget(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = (WORK / "kernel.macho.trustcache").read_bytes()
        cls.receipt = t.load(WORK / "target.json")
        n, a, b, c = struct.unpack_from("<IIII", cls.data)
        assert n == 3 and a == 16
        cls.mods = (cls.data[a:b], cls.data[b:c], cls.data[c:])

    def test_provenance(self):
        a, b, c = self.mods
        self.assertEqual(t.stock_bundle(a, b), (WORK / "original-static-system.bundle").read_bytes())
        self.assertEqual(t.board_bundle(a, b, c), self.data)
        self.assertEqual([len(t.entries(m)) for m in self.mods], [3584, 115, 5])
        for i, name in enumerate(("StaticTrustCache", "Cryptex1,SystemTrustCache")):
            self.assertEqual(t.sc.sha(self.mods[i]), self.receipt["components"][name]["module_sha256"])
        self.assertEqual(t.sc.sha(c), self.receipt["project_module_sha256"])

    def test_bad_module(self):
        for index in range(3):
            for change in (lambda m: m[:-1], lambda m: m[:4] + bytes(16) + m[20:],
                           lambda m: m[:24] + m[48:72] + m[48:],
                           lambda m: m[:-1] + bytes([m[-1] ^ 1])):
                bad = list(self.mods)
                bad[index] = change(bad[index])
                with self.assertRaises(ValueError):
                    t.board_bundle(*bad)
        a, b, c = self.mods
        with self.assertRaises(ValueError):
            t.board_bundle(b, a, c)

    def test_mismatched_identity(self):
        bad = json.loads(json.dumps(self.receipt["files"]))
        bad["sbin/launchd.ios"]["module"] = 2
        with self.assertRaises(ValueError):
            t.guard(self.mods, bad)
        del bad["usr/libexec/amfid"]
        with self.assertRaises(ValueError):
            t.guard(self.mods, bad)

    def test_runtime_guard(self):
        code = t.guard(self.mods, self.receipt["files"])
        self.assertEqual(code, (WORK / "NX721JTargetTrust26.inc").read_text())
        harness = """
#include <stdint.h>
#include <assert.h>
#include <setjmp.h>
static jmp_buf trap;
static int num_static_trust_caches, num_engineering_trust_caches, next, fail_at;
enum { KERN_SUCCESS=0, kTCQueryTypeStatic=1 };
typedef struct { void *a; void *b; } TrustCacheQueryToken_t;
#define panic(...) longjmp(trap,1)
static int check_trust_cache_runtime_for_uuid(const uint8_t *id) {
    assert(id && next<3);
    return next++ == fail_at;
}
static int query_trust_cache(int q,const uint8_t *id, TrustCacheQueryToken_t *token) {
    assert(q==kTCQueryTypeStatic && id && token && next>=3 && next<12);
    return next++ == fail_at;
}
static void verify(void)
""" + code + """
static int rejects(int a, int b, int failure) {
    num_static_trust_caches=a; num_engineering_trust_caches=b;
    next=0;fail_at=failure;
    if(setjmp(trap))return 1;
    verify();return 0;
}
int main(void){
    for(int a=0;a<=3;a++)for(int b=0;b<=2;b++)
        assert(rejects(a,b,-1)==(a!=2||b!=1));
    for(int i=0;i<12;i++)assert(rejects(2,1,i));
    assert(!rejects(2,1,-1)&&next==12);
}
"""
        with tempfile.TemporaryDirectory() as d:
            c = Path(d) / "guard.c"
            c.write_text(harness)
            exe = c.with_suffix("")
            subprocess.run(["xcrun","clang","-Wall","-Werror","-fsanitize=address,undefined",c,"-o",exe],check=True)
            subprocess.run([exe],check=True)

    def test_rebuild(self):
        receipt = t.load(WORK / "native-link/native-objects.json")
        with tempfile.TemporaryDirectory(dir=LAB / "r11") as d:
            built = early_security26.build(LAB.parents[1],Path(d),target=t.guard(self.mods,self.receipt["files"]))
            self.assertEqual(built, receipt)

    def test_layout(self):
        plan = t.load(WORK / "placement.json")
        self.assertEqual(len(plan["original_code"]), 11)
        self.assertEqual(plan["amfi_personality"]["IOResourceMatch"], "IOBSD")
        self.assertTrue(plan["unresolved_initializer"])
        self.assertFalse(plan["executable_emitted"])
        self.assertEqual(t.digest(t.HERE / "native-23G90.toml"),plan["profile_sha256"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
