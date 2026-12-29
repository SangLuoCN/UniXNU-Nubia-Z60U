"""Rebuild the K80 starter for an OS volume with /redwood as its support tree."""

import difflib
import tempfile
from pathlib import Path

from firmware26 import call, require


def build(install, cache, out):
    stage = install["stage_build_pid1"]
    original = stage.__globals__["PID1_BASE_PATCH"]
    init = cache / "hakios-arm64e-dada/userland/userland/src/init.c"
    with tempfile.TemporaryDirectory(dir=out) as scratch:
        tmp = Path(scratch)
        patched = tmp / "init.c"
        call("patch", "-p1", "-i", original, "-o", patched, init)
        old = init.read_text()
        src = patched.read_text()
        anchor = 'static const char *base = "";'
        require(src.count(anchor) == 1, "PID 1 resource base changed")
        fixed = src.replace(anchor, 'static const char *base = "/redwood";')
        data_buffer = "static char skeleton[1024 * 1024];"
        require(fixed.count(data_buffer) == 1, "Unexpected template allocation")
        fixed = fixed.replace(data_buffer, "static char skeleton[2 * 1024 * 1024];")
        local = tmp / "init.patch"
        local.write_text(
            "".join(
                difflib.unified_diff(
                    old.splitlines(True), fixed.splitlines(True), fromfile="a/init.c", tofile="b/init.c"
                )
            )
        )
        stage.__globals__["PID1_BASE_PATCH"] = local
        try:
            stage(cache, tmp, None)
        finally:
            stage.__globals__["PID1_BASE_PATCH"] = original
        import json
        import shutil

        dst = out / "pid1"
        dst.mkdir(exist_ok=True)
        new = tmp / "pid1"
        text = (new / "init.c").read_text()
        require(
            'static const char *base = "/redwood";' in text
            and 'in_image("/etc/var.skel")' in text
            and 'run_rc(in_image("/etc/rc"))' in text,
            "Boot resource paths",
        )
        rec = json.loads((new / "pid1-receipt.json").read_text())
        rec.update(binary=str(dst / "init"), resource_base="/redwood", template_capacity=2 << 20)
        (new / "pid1-receipt.json").write_text(json.dumps(rec, indent=2) + "\n")
        for path in new.iterdir():
            shutil.copy2(path, dst / path.name)
