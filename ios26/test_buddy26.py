"""Run the actual opt-in preference policy on the captured and mutated plists."""
from pathlib import Path
import plistlib
import subprocess
import tempfile

import buddy26

HARNESS = r'''
#include <assert.h>
#include "NX721JBuddyPolicy26.h"
static unsigned char file[512];
static size_t length;
static int writes, changed, fault;

static int read_pref(void *cookie, const char *path, void *out, size_t cap, size_t *size) {
    (void)cookie;
    assert(!strcmp(path,nx26BuddyPath));
    if (fault == 1) return ENOENT;
    if (fault == 2) return EPERM;
    if (fault == 3 && writes) return EIO;
    if (length > cap) return EINVAL;
    memcpy(out,file,length);
    *size = length;
    return 0;
}
static int write_pref(void *cookie, const char *path, const void *data, size_t size) {
    (void)cookie;
    assert(!strcmp(path,nx26BuddyPath));
    assert(data == nx26BuddyAfter && size == sizeof(nx26BuddyAfter));
    ++writes;
    if (fault == 4) return ENOSPC;
    memcpy(file,data,size);
    length = size;
    if (fault == 5) file[10] ^= 1;
    return 0;
}
static void reset(int failure) {
    fault = failure;
    writes = 0;
    length = sizeof(nx26BuddyBefore);
    memcpy(file,nx26BuddyBefore,length);
}
int main(void) {
    struct Nx26MigrationOps ops = {NULL, read_pref, write_pref, NULL};
    reset(0);
    assert(!nx26_buddy_apply(&ops,&changed) && changed && writes == 1);
    assert(!nx26_buddy_apply(&ops,&changed) && !changed && writes == 1);
    reset(0);
    for (size_t i=0; i<length; ++i) {
        file[i] ^= 1;
        assert(nx26_buddy_apply(&ops,&changed) == EAGAIN && !writes && !changed);
        file[i] ^= 1;
    }
    --length;
    assert(nx26_buddy_apply(&ops,&changed) == EAGAIN && !writes);
    length = sizeof(file);
    assert(nx26_buddy_apply(&ops,&changed) == EINVAL && !writes);
    int errors[] = {0, ENOENT, EPERM, EIO, ENOSPC, EIO};
    for (int i=1; i<=5; ++i) {
        reset(i);
        assert(nx26_buddy_apply(&ops,&changed) == errors[i] && !changed && writes == (i>=3));
    }
    return 0;
}
'''


def main(base):
    ref = base / "references/UniXNU-zorn"
    before, after = buddy26.pair(ref, "apply")
    assert buddy26.pair(ref, "restore") == (after, before)
    assert plistlib.loads(after) == dict(plistlib.loads(before), ForceNoBuddy=True)
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "test.c").write_text(HARNESS)
        for mode in ("apply", "restore"):
            header, _ = buddy26.generate(ref, mode)
            (root / buddy26.HEADER).write_text(header)
            subprocess.run(["xcrun", "clang", "-std=c11", "-Wall", "-Wextra", "-Werror",
                            "-Wno-unused-function", "-fsanitize=address,undefined",
                            "-I", root, "-I", buddy26.HERE, root / "test.c", "-o", root / "test"], check=True)
            subprocess.run([root / "test"], check=True)
    print("PASS K80 Buddy apply/restore, exact preimage, idempotence, IO faults and readback", flush=True)


if __name__ == "__main__":
    main(buddy26.HERE.parents[2])
