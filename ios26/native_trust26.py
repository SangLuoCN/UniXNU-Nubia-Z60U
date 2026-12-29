"""Compile isolated 23G90 startup objects without publishing a kernel or changing the baseline."""

import hashlib
import json
import subprocess
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
GUARD = HERE / "NX721JNativeTrust26.inc"
CALLS = (
    "trust_cache_runtime_init",
    "load_static_trust_cache",
    "static_trust_cache_capabilities",
)


def check(value, message):
    if not value:
        raise ValueError(message)


def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def patched_startup(source, reference_patch):
    # Use the pinned UniXNU opt-in conditional. The board adds an intervening
    # explanation to upstream startup.c, so a literal upstream hunk won't match.
    origin = "#ifndef BCM2837"
    updated = "#if !defined(BCM2837) || (defined(XNU_NATIVE_TRUST_CACHE) && XNU_NATIVE_TRUST_CACHE)"
    check(
        f"-{origin}\n+{updated}\n" in reference_patch, "unexpected trust runtime patch"
    )
    start = source.index(origin + "\n")
    stop = source.index("#endif /* !BCM2837 */", start)
    region = source[start:stop]
    check(region.count("#if") == 1 and "#else" not in region, "startup guard changed")
    first, last = [name + "();" for name in CALLS[:2]]
    check(
        region.count(first) == region.count(last) == 1
        and region.index(first) < region.index(last),
        "trust cache startup changed",
    )
    check(
        source.count(origin) == 1
        and source.index("kernel_startup_initialize_upto(STARTUP_SUB_LOCKDOWN);")
        > stop,
        "startup phase changed",
    )
    region = region.replace(origin, updated, 1).replace(
        last,
        last + "\n#if defined(XNU_NATIVE_TRUST_CACHE) && XNU_NATIVE_TRUST_CACHE\n"
        '#include "NX721JNativeTrust26.inc"\n#endif',
    )
    return source[:start] + region + source[stop:]


def compile_startup(lab, work, *, target=None):
    kernel = lab / "kernel"
    patch = lab / "UniXNU/patches/xnu/native-trust-cache-runtime.patch"
    (recipe,) = (kernel / "obj26").rglob("startup.o.json")
    params = json.loads(recipe.read_text().strip().rstrip(","))
    args = params["arguments"]
    source = kernel / "xnu-src/osfmk/kern/startup.c"
    baseline = recipe.with_suffix("")
    check(
        args[2:5] == [str(source), "-o", "startup.o"]
        and "-c" in args
        and not any("XNU_NATIVE_TRUST_CACHE" in x for x in args),
        "different startup recipe",
    )
    before = digest(baseline)
    work.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=work) as tmp:
        folder = Path(tmp)
        changed = folder / source.name
        text = patched_startup(source.read_text(), patch.read_text())
        required = set(CALLS)
        if target is not None:
            marker = '#include "NX721JNativeTrust26.inc"'
            check(text.count(marker) == 1, "static cache guard missing")
            text = text.replace(marker, marker + '\n#include "NX721JTargetTrust26.inc"')
            (folder / "NX721JTargetTrust26.inc").write_text(target)
            required.update(("query_trust_cache", "check_trust_cache_runtime_for_uuid", "num_static_trust_caches", "num_engineering_trust_caches"))
        changed.write_text(text)

        def build(src, flags, name):
            output = folder / name
            cmd = args.copy()
            cmd[2], cmd[4] = str(src), str(output)
            subprocess.run(cmd + flags, cwd=params["directory"], check=True)
            imports = subprocess.check_output(["xcrun", "nm", "-u", output], text=True)
            return output, {
                line.split()[-1] for line in imports.splitlines() if line.strip()
            }

        fresh, previous = build(source, [], "old.o")
        check(digest(fresh) == before, "startup baseline cannot be reproduced")
        quote = [
            "-iquote",
            str(source.parent),
            "-iquote",
            str(HERE),
            f"-ffile-prefix-map={folder}=nx26-generated",
        ]
        _, disabled = build(changed, quote, "disabled.o")
        check(previous == disabled, "legacy startup references changed")
        result, actual = build(
            changed, quote + ["-DXNU_NATIVE_TRUST_CACHE=1"], "native.o"
        )
        check(
            {f"_{f}" for f in required} == actual - previous and not previous - actual,
            f"unexpected startup dependencies {sorted(actual - previous)} or dropped {sorted(previous - actual)}",
        )
        check(digest(baseline) == before, "baseline object modified")
        dest = work / "startup.native.o"
        dest.write_bytes(result.read_bytes())
        return {
            "baseline": before,
            "original_source": digest(source),
            "recipe": digest(recipe),
            "upstream_patch": digest(patch),
            "guard": digest(GUARD),
            **({"target_guard": digest(folder / "NX721JTargetTrust26.inc")} if target is not None else {}),
            "patched_source": digest(changed),
            "native_object": digest(dest),
            "new_imports": sorted(actual - previous),
            "legacy_imports_unchanged": True,
            "kernel_linked": False,
            "bootable": False,
        }
