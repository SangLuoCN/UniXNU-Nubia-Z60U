"""Build and verify the native-security startup group offline.

Only the original prelinked components may supply the three interfaces.
Do not install these objects on a stand-alone compatibility kernel.
"""

import json
import subprocess
import tempfile
from pathlib import Path

from native_trust26 import check, compile_startup, digest

HERE = Path(__file__).resolve().parent


def change(s, before, after):
    check(s.count(before) == 1, "source drift: " + before)
    return s.replace(before, after)


def bootstrap(s):
    entry = "void\nKLDBootstrap::loadSecurityExtensions(void)\n{"
    s = change(
        s,
        entry,
        """#include "NX721JSecurity26.h"
extern "C" unsigned nx26_started_extensions;
"""
        + entry
        + """
    unsigned started = 0;""",
    )
    old = """OSKext::loadKextWithIdentifier(bundleID->getCStringNoCopy(),
			    /* allowDefer */ false);"""
    # The original loader starts dependencies and calls the actual kmod start.
    finish = s.index("finish:\n", s.index(entry))
    tail = s[finish:]
    s = change(
        s[:finish],
        old,
        """const unsigned bit = nx26_extension(bundle_id);
            if (bit && (!theKext->isPrelinked() || (started & bit))) {
                panic("NX26 invalid native security bundle %s", bundle_id);
            }
            const OSReturn status = """
        + old
        + """
            if (bit) {
                if (status != kOSReturnSuccess || !theKext->isLoaded() || !theKext->isStarted()) {
                    panic("NX26 security extension failed %s (%d)", bundle_id, status);
                }
                started |= bit;
            }""",
    )
    return (
        s
        + """    if (started != NX_REQUIRED) {
        panic("NX26 missing native security component (%u)", started);
    }
    nx26_started_extensions = started;
"""
        + tail
    )


def mac(s):
    entry = "void\nmac_policy_initmach(void)\n{"
    s = change(
        s,
        entry,
        """#include <libkern/img4/interface.h>
#include <libkern/amfi/amfi.h>
#include <libkern/coretrust/coretrust.h>
#include "NX721JSecurity26.h"
extern unsigned nx26_started_extensions;
SECURITY_READ_ONLY_LATE(unsigned) nx26_started_extensions = 0;
void nx26_require_security(void);
void nx26_require_security(void)
{
    unsigned policies = 0;
    for (unsigned i = 0; i <= mac_policy_list.maxindex; ++i) {
        const struct mac_policy_conf *policy = mac_policy_list.entries[i].mpc;
        if (policy && policy->mpc_name && !strcmp(policy->mpc_name, "AMFI")) {
            if (!policy->mpc_ops || !policy->mpc_ops->mpo_vnode_check_signature ||
                !policy->mpc_ops->mpo_policy_syscall) {
                panic("NX26 incomplete AMFI MAC policy");
            }
            ++policies;
        }
    }
    const unsigned providers = (coretrust ? NX_CORETRUST : 0)
                             | (img4if ? NX_IMAGE4 : 0) | (amfi ? NX_AMFI : 0);
    if (!nx26_ready(nx26_started_extensions, providers, policies, mac_late)) {
        panic("NX26 security initialization incomplete (%u %u %u)",
              nx26_started_extensions, providers, policies);
    }
}
"""
        + entry,
    )
    return change(
        s,
        """		load_security_extensions_function();
	}
	mac_late = 1;""",
        """		load_security_extensions_function();
	}
    nx26_require_security();
	mac_late = 1;""",
    )


def compatibility(s):
    # Leave the existing sandbox in place. Only the real provider may own AMFI,
    # which was required and checked immediately before mac_late became true.
    start = s.index("static const struct mac_policy_ops miniamfi_ops")
    stop = s.index(
        "/*",
        s.index(
            "SECURITY_READ_ONLY_LATE(static mac_policy_handle_t) miniamfi_handle;",
            start,
        ),
    )
    s = s[:start] + s[stop:]
    return change(
        s,
        """	mac_policy_register(&miniamfi_conf, &miniamfi_handle, NULL);
	mac_policy_register(&minisandbox_conf, &minisandbox_handle, NULL);""",
        """    if (mac_policy_register(&minisandbox_conf, &minisandbox_handle, NULL)) {
        panic("NX26 sandbox registration failed");
    }""",
    )


def unit(kernel, folder, name, edit):
    (recipe,) = (kernel / "obj26").rglob(name + ".json")
    spec = json.loads(recipe.read_text().strip().rstrip(","))
    source = Path(spec["file"])
    baseline = recipe.with_suffix("")
    args = spec["arguments"]
    check(
        args[2:5] == [str(source), "-o", name]
        and "-c" in args
        and source.is_relative_to(kernel / "xnu-src"),
        "bad recipe",
    )
    with tempfile.TemporaryDirectory(dir=folder) as t:
        scratch = Path(t)

        def compile_one():
            subprocess.run(args, check=True, cwd=spec["directory"])
            if name == "bootstrap.cpo":
                # Match XNU libsa/conf/Makefile.template's two post-link passes.
                obj = Path(args[4])
                tool = kernel / "obj26/SETUP/setsegname/setsegname"
                for mode, origin, dest in [
                    ("-s", "__TEXT", "__KLD"),
                    ("-i", "__KLD", "__KLDDATA"),
                ]:
                    tmp = scratch / "postprocessed"
                    subprocess.run(
                        [tool, mode, origin, "-n", dest, "-o", tmp, obj], check=True
                    )
                    tmp.replace(obj)

        args[4] = str(scratch / "old.o")
        compile_one()
        check(
            digest(scratch / "old.o") == digest(baseline), "baseline mismatch " + name
        )
        modified = scratch / source.name
        modified.write_text(edit(source.read_text()))
        args[2] = str(modified)
        args[4] = str(scratch / name)
        args.extend(
            [
                "-iquote",
                str(source.parent),
                "-iquote",
                str(HERE),
                f"-ffile-prefix-map={scratch}=nx26-generated",
            ]
        )
        compile_one()
        result = folder / name
        result.write_bytes((scratch / name).read_bytes())
        check(digest(result) != digest(baseline), "unchanged unit " + name)
        return {
            "source": digest(source),
            "baseline": digest(baseline),
            "edited": digest(modified),
            "object": digest(result),
        }


def kext_start(source):
    start = "OSReturn\nOSKext::start(bool startDependenciesFlag)"
    source = change(source, start, 'extern "C" int mac_late;\n' + start)
    hook = "\t\tresult = startfunc(kmod_info, kmodStartData);\n\t}\n"
    return change(source, hook, hook + '#include "NX721JEarlyAMFI26.inc"\n')


def build(base, folder, *, target=None):
    lab = base / ".local-build/nx26"
    kernel = lab / "kernel"
    folder.mkdir(parents=True, mode=0o700, exist_ok=True)
    report = {
        "startup": compile_startup(lab, folder, target=target),
        "contract": digest(HERE / "NX721JSecurity26.h"),
    }
    for name, ed in [
        ("bootstrap.cpo", bootstrap),
        ("mac_base.o", mac),
        ("kern_minimac.o", compatibility),
    ]:
        report[name] = unit(kernel, folder, name, ed)
    if target is not None:
        from native_target26 import runtime_source
        report["OSKext.cpo"] = unit(kernel, folder, "OSKext.cpo", kext_start)
        report["early_hook_sha256"] = digest(HERE / "NX721JEarlyAMFI26.inc")
        report["kern_trustcache.o"] = unit(
            kernel, folder, "kern_trustcache.o", lambda s: runtime_source(lab, s)
        )
    # No substitute provider may be selected. No linking or packaging here.
    (stub,) = (kernel / "obj26").rglob("miniamfi.o")
    check(
        not subprocess.check_output(["xcrun", "nm", "-gU", stub], text=True).strip(),
        "unexpected legacy exports",
    )
    report.update(
        incompatible_objects=["miniamfi.o"],
        linked=False,
        bootable=False,
        hardware_tested=False,
    )
    return report


def stage_host_objects(kernel, dest, report, *, target=None):
    """Only swap units in the scratch link, never in the working kernel or R9B."""
    import shutil

    check(
        dest.is_relative_to(kernel.parent) and dest.name.startswith("partial-link-"),
        "scratch only",
    )
    plan = build(kernel.parents[2], report / "native-group", target=target)
    paths = dest / "obj26/DEVELOPMENT_ARM64_ZORN/link.filelist"
    units = [Path(s) for s in paths.read_text().splitlines()]
    names = {
        "startup.o": "startup.native.o",
        "bootstrap.cpo": "bootstrap.cpo",
        "mac_base.o": "mac_base.o",
        "kern_minimac.o": "kern_minimac.o",
    }
    if target is not None:
        names["kern_trustcache.o"] = "kern_trustcache.o"
        names["OSKext.cpo"] = "OSKext.cpo"
    for obj, n in names.items():
        (original,) = (f for f in units if f.name == obj)
        replacement = report / "native-group" / n
        baseline = kernel / "obj26" / original.relative_to(dest / "obj26")
        check(
            not original.samefile(baseline) and digest(original) == digest(baseline),
            "working object alias",
        )
        check(
            digest(replacement)
            == (
                plan["startup"]["native_object"]
                if obj == "startup.o"
                else plan[obj]["object"]
            ),
            "security unit changed",
        )
        shutil.copyfile(replacement, original)
    # The isolated native configuration requires all three registered providers
    # and a real AMFI MAC policy before it can proceed. There is no fallback.
    (compat,) = (p for p in units if p.name == "miniamfi.o")
    check(
        digest(compat) == digest(kernel / "obj26" / compat.relative_to(dest / "obj26")),
        "compatibility object drift",
    )
    units.remove(compat)
    paths.write_text("".join(str(f) + "\n" for f in units))
    (report / "native-objects.json").write_text(json.dumps(plan, indent=2) + "\n")


def host_link(base, destination, *, target=None):
    import common26

    base = base.resolve()
    lab = base / ".local-build/nx26"
    destination = destination.resolve()
    check(
        destination.is_relative_to(lab / ("r11" if target is not None else "r10")) and not destination.exists(),
        "fresh isolated path required",
    )
    destination.mkdir(parents=True, mode=0o700)
    common26.link_audit(
        base / "references/UniXNU-zorn",
        lab,
        output=base / "Z60U-output/NX721J-iOS26.6.2",
        snapshots=base / "inputs/NX721J-R28-install",
        trace=destination,
        capture="R10-host",
        target_trust=target,
    )
    k = destination / "linked/kernel.macho"
    syms = subprocess.check_output(["xcrun", "nm", "-n", k], text=True)
    check(
        not subprocess.check_output(["xcrun", "nm", "-u", k]).strip(),
        "unresolved symbols at host link",
    )
    for name in (
        "_nx26_require_security",
        "_nx26_started_extensions",
        "_amfi_interface_register",
        "_img4_interface_register",
        "_coretrust_interface_register",
        "_load_static_trust_cache",
        "_static_trust_cache_capabilities",
        "_trust_cache_runtime_init",
        "_IOKitBSDInit",
        "_minisandbox_conf",
        "_zorn26SignedNativeRootMatches",
        "_zornVerifyRootReadPolicy26",
    ):
        check((" " + name + "\n") in syms, "missing symbol " + name)
    for name in ("_miniamfi_init", "_miniamfi_conf", "_miniamfi_policy_syscall"):
        check((" " + name + "\n") not in syms, "competing registration " + name)
    print("PASS isolated native startup link", digest(k), "No boot image.")
