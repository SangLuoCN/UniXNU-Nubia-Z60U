"""K80 23G90 standard single-kernel path. No fileset or native-security trial objects."""

import json
import secrets
import shutil
import subprocess
import tempfile
from pathlib import Path

import capture9 as previous
import capture26
import progress26
from capture9 import UNITS, obj_path
from capture26 import compile_storage, insert, swap
from firmware26 import require, sha

HERE = Path(__file__).resolve().parent
HEADERS = previous.HEADERS + ["NX721JMilestones26.h"]
# R6, R7, R8, R9, R9B each own an earlier 512-page region.
REL, ABS = 14944768, 122169600
GAP = "3ad275469802ae47f8b8206d4842c06fe0609f1bc89211c167d5da1d9f5fd3aa"


def gap_ok(base):
    # The archived double scan proves the extent of the reserved gap. It
    # cannot establish the current contents. Check all pages again on-device
    # in the kernel worker before its first write, then each page before use.
    require(capture26.gap_ok(base) == GAP, "archived gap scan changed")
    archive = base / "Z60U-output"
    last = archive / "NX721J-23G90-R9B/boot/verified.json"
    require(
        sha(last) == "7ae0606068837a4b6ff0ac7cacfceac87962bfb844d3bd719867393347e54241",
        "R9B receipt changed",
    )
    history = []
    for i, label in enumerate(("R6", "R7", "R8", "R9", "R9B")):
        v = json.loads(
            (archive / f"NX721J-23G90-{label}/boot/verified.json").read_bytes()
        )
        t = v["trace"]
        require(
            (t["relative_lba"], t["absolute_lba"], t["block_count"], t["block_size"])
            == (14942208 + 512 * i, 122167040 + 512 * i, 512, 4096),
            "earlier trace range",
        )
        history.append(t["trial_id"])
    require(
        len(set(history)) == 5
        and REL == 14942208 + 512 * len(history)
        and ABS == REL + 107224832
        and 14680320 < REL < REL + 512 < 15466496,
        "R10 log extent",
    )
    return GAP


def headers(d):
    previous.headers(d)
    shutil.copyfile(HERE / HEADERS[-1], d / HEADERS[-1])
    path = d / "NX721JTerminal26.h"
    path.write_text(path.read_text().replace("NX R9:", "NX R10:"))
    path = d / "NX721JTrace26.h"
    path.write_text(
        swap(
            path.read_text(),
            "Base = 122168576;  // R9 follows R6 through R8",
            "Base = 122169600;  // R10 follows R9B",
        )
    )
    path = d / "NX721JTraceStore26.inc"
    text = swap(
        path.read_text(),
        "kZornUnixnuFirst + 57ULL * 262144 + 1536);",
        "kZornUnixnuFirst + 57ULL * 262144 + 2560);",
    )
    text = insert(
        text,
        "static void nxWriter(void *,wait_result_t) {",
        """#include "NX721JMilestones26.h"
static bool nx10_blank(void) {
    for (unsigned i=0;i<NxTrace::Count;++i) {
        if (!nxContext() || nx6Slot || nx6Issued) return false;
        IOLockLock(gHost.lock);
        const bool ok=nxContext() && (i!=0 || validateRetainedGptLocked()) &&
            read4kLocked(0,NxTrace::Base+i,1,nxReadback)==kIOReturnSuccess &&
            memcmp(nxReadback,nxZero,sizeof(nxReadback))==0;
        IOLockUnlock(gHost.lock);
        if (!ok) return false;
    }
    return true;
}""",
    )
    text = insert(
        text,
        "    uint64_t last=0;",
        """    if (!nx10_blank()) {
        __atomic_store_n(&nxStopped,1u,__ATOMIC_RELEASE);
        (void)thread_terminate(current_thread());
        return;
    }
    NxMilestones::Schedule schedule={};""",
    )
    text = swap(
        text,
        """        if (!nx6Slot || closing || now-last>=5000000ULL ||
            count==NxTrace::Capacity || (count && now-last>=750000ULL)) {""",
        """        bool priority=false;
        for (unsigned j=0;j<count;++j) {
            const unsigned code=nxQueue[nxFirst+j].event.code;
            schedule.observe(code,now);
            priority=priority || NxMilestones::prompt(code);
        }
        const bool regular=!nx6Slot || closing || now-last>=5000000ULL ||
            count==NxTrace::Capacity || (count && now-last>=750000ULL);
        if (schedule.flush(regular,priority)) {""",
    )
    path.write_text(
        swap(text, "        IOSleep(150);", "        IOSleep(schedule.pollMs(now));")
    )


def change(name, text):
    text = previous.change(name, text)
    if name == "kern_exec":
        text = insert(
            text,
            '    else if (!strcmp(excpath,"/usr/libexec/launchd_cache_loader")) nx6_service=4;',
            """    else if (!strcmp(excpath,"/usr/libexec/watchdogd")) nx6_service=5;
    else if (!strcmp(excpath,"/usr/libexec/installd")) nx6_service=6;
    else if (!strcmp(excpath,"/usr/libexec/lsd")) nx6_service=7;""",
            after=True,
        )
        text = insert(
            text,
            "\t\tzorn26_hide_placeholders_reset_once(p);",
            "        nx6_emit(0x161,0,zorn26_migration_boot_active ? 1 : 0,0);",
            after=True,
        )
    if name == "stage":
        text = insert(
            text,
            "    error = vnode_lookup(native_staged_apps_marker, VNODE_LOOKUP_NOFOLLOW, &marker, ctx);",
            "    nx6_emit(0x162,0,(unsigned)error,0);",
            after=True,
        )
    if name == "bsd_init":
        text = insert(
            text,
            "extern kern_return_t IOKitBSDInit(void );",
            "static int nx10_bsd_status = -1;",
        )
        text = swap(
            text,
            "\treturn IOKitBSDInit();",
            """    kern_return_t status = IOKitBSDInit();
    __atomic_store_n(&nx10_bsd_status,(int)status,__ATOMIC_RELEASE);
    return status;""",
        )
        text = insert(
            text,
            "        nx7_report_registration();",
            "        nx6_emit(0x160,0,(uint32_t)__atomic_load_n(&nx10_bsd_status,__ATOMIC_ACQUIRE),0);",
            after=True,
        )
    return text


def source_pins():
    return {
        n: sha(HERE / n)
        for n in ("capture9.py", "capture7.py", "capture26.py", "progress26.py")
    }


def compile_trace(kernel, dest, report, *, isolated=False, ram_trace=False, k80_identity=False):
    base = kernel.parents[2]
    receipt = {
        "builder": sha(Path(__file__)),
        "sources": source_pins(),
        "r7_builder": sha(HERE / "capture7.py"),
        "parent": sha(HERE / "capture26.py"),
        "previous_instrumentation": sha(HERE / "progress26.py"),
        "preflight": gap_ok(base),
        "headers": {n: sha(HERE / n) for n in HEADERS},
    }
    tree = kernel / "xnu-src"
    with tempfile.TemporaryDirectory(dir=report) as tmp:
        d = Path(tmp)
        headers(d)
        names = HEADERS
        relative, absolute = REL, ABS
        if ram_trace:
            import ram_trace26 as rt
            require(isolated or k80_identity,"COW diagnostic profile mismatch")
            profile=rt.profile_name(isolated,k80_identity)
            rt.preflight(base,profile)
            rt.headers(d,profile)
            relative, absolute = rt.window(profile)
            receipt["ram_trace_profile"]=profile
            names = HEADERS + list(rt.extras(profile))
            receipt["ram_trace_builder"] = sha(Path(rt.__file__))
        receipt["emitted_headers"] = {n: sha(d / n) for n in names}
        stage = tree / "EXTERNAL_HEADERS/zorn26/ZornNativeStagedApps26.inc"
        (d / stage.name).write_text(change("stage", stage.read_text()))
        sessions = stage.with_name("ZornSessionDirectories26.inc")
        session_log = insert(
            sessions.read_text(),
            "        (va.va_mode & 0022))) error = EINVAL;",
            """    if (VATTR_IS_SUPPORTED(&va,va_uid) && VATTR_IS_SUPPORTED(&va,va_gid) &&
        VATTR_IS_SUPPORTED(&va,va_mode))
        nx6_emit(0x11a,error,((uint64_t)va.va_uid<<32)|(uint32_t)va.va_gid,
            ((uint64_t)(uint32_t)zorn26_session_dir_index<<32)|(uint32_t)va.va_mode);""",
            after=True,
        )
        if isolated:
            import setup_ram26
            session_log = setup_ram26.isolate_session(session_log)
        (d / sessions.name).write_text(session_log)
        receipt["session"] = sha(d / sessions.name)
        tag = secrets.token_bytes(16)
        (d / "nx6_id.h").write_text(
            "static const uint8_t nx6Id[16] __attribute__((used,aligned(16)))={"
            + ",".join(map(str, tag))
            + "};\n"
        )
        receipt.update(
            trial_id=tag.hex(),
            relative_lba=relative,
            absolute_lba=absolute,
            block_count=512,
            block_size=4096,
            stage_base=sha(stage),
            stage=sha(d / stage.name),
        )
        desktop=ram_trace and not isolated
        for name in UNITS+(('kern_exit','sys_generic') if desktop else ()):
            recipe = obj_path(kernel, name)
            conf = json.loads(recipe.read_text().strip().rstrip(","))
            args = conf["arguments"]
            source = Path(conf["file"])
            before = recipe.with_suffix("")
            target = dest / "obj26" / before.relative_to(kernel / "obj26")
            require(
                source.is_relative_to(tree)
                and source.stem == name
                and args[2:5] == [str(source), "-o", before.name]
                and "-c" in args
                and not before.samefile(target)
                and sha(before) == sha(target),
                "original XNU object",
            )
            args[4] = str(d / "baseline.o")
            subprocess.run(args, check=True, cwd=conf["directory"])
            require(
                sha(d / "baseline.o") == sha(before),
                "recompiled XNU baseline mismatch " + name,
            )
            modified = d / source.name
            contents = source.read_text() if name in ('kern_exit','sys_generic') else change(name, source.read_text())
            if desktop:
                import desktop10
                contents=desktop10.edit(name,contents)
            if ram_trace and name == "kern_exec":
                contents = rt.add_services(contents)
            modified.write_text(contents)
            args[2] = str(modified)
            args[4] = str(target)
            args.extend(["-iquote", str(source.parent), "-iquote", str(tree / "bsd")])
            subprocess.run(args, check=True, cwd=conf["directory"])
            require(sha(target) != sha(before), "unchanged " + name)
            receipt[name] = {
                "source": sha(source),
                "baseline": sha(before),
                "diagnostic": sha(target),
                "edited_source": sha(modified),
                "recipe": sha(recipe),
            }
        compile_storage(
            kernel, d, base, receipt, dest / "board-objs/1233-ZornUfsCore26.cpo",cow=ram_trace and not isolated
        )
    (report / "objects.json").write_text(json.dumps(receipt, indent=2) + "\n")
    print(
        "PASS byte-exact XNU objects and K80 UFS baseline, rebuilt for R10 trace",
        tag.hex(),
    )


def recompile(base, ws, reference):
    import common26

    lab = base / ".local-build/nx26"
    original = base / "Z60U-output/NX721J-iOS26.6.2"
    gap_ok(base)
    require(
        sha(original / "linked/kernel.macho") == progress26.R4_KERNEL,
        "original changed",
    )
    result = ws / "progress"
    result.mkdir(parents=True, exist_ok=False)
    for path in ["tc", "pid1"]:
        shutil.copytree(original / path, result / path)
    common26.link_audit(
        reference,
        lab,
        output=original,
        snapshots=base / "inputs/NX721J-R28-install",
        trace=result,
        capture="R10",
    )
    return check_kernel(result, original, lab)


def check_kernel(result, original, lab, *, ram_trace=False):
    read = lambda path: json.loads(path.read_bytes())
    base = lab.parents[1]
    obj = read(result / "objects.json")
    names = HEADERS
    relative, absolute = REL, ABS
    require(("ram_trace_builder" in obj) == ram_trace, "Unexpected trace variant")
    if ram_trace:
        import ram_trace26 as rt
        profile=obj["ram_trace_profile"]
        rt.preflight(base,profile)
        relative, absolute = rt.window(profile)
        names = HEADERS + list(rt.extras(profile))
        rt.check(result)
    require(obj["sources"] == source_pins(), "source history changed")
    require(sha(HERE / "capture7.py") == obj["r7_builder"], "R7 builder drift")
    require(sha(HERE / "capture26.py") == obj["parent"], "R6 source drift")
    require(
        sha(HERE / "progress26.py") == obj["previous_instrumentation"]
        and obj["builder"] == sha(Path(__file__))
        and obj["preflight"] == gap_ok(base)
        and obj["headers"] == {n: sha(HERE / n) for n in HEADERS},
        "R10 source or gap drift",
    )
    require(
        (
            obj["relative_lba"],
            obj["absolute_lba"],
            obj["block_count"],
            obj["block_size"],
        )
        == (relative, absolute, 512, 4096),
        "wrong R10 range",
    )
    with tempfile.TemporaryDirectory(dir=lab) as tmp:
        d = Path(tmp)
        headers(d)
        if ram_trace:
            rt.headers(d,profile)
        require(
            obj["emitted_headers"] == {n: sha(d / n) for n in names},
            "R10 stage drift",
        )
    build = read(result / "linked/build-manifest.json")
    prior = read(original / "linked/build-manifest.json")
    for name in [
        "profile",
        "target",
        "group_counts",
        "total_objects",
        "undefined_symbols",
        "root_sha256",
        "root_uuid",
        "trust_cdhashes",
    ]:
        expect=prior[name]
        if obj.get('ram_trace_profile') in ('RAM10', 'RAM11', 'RAM12', 'RAM13', 'RAM14', 'RAM15', 'RAM16', 'RAM17', 'RAM18', 'RAM19', 'RAM20', 'RAM21', 'RAM22', 'RAM23', 'RAM24', 'RAM25', 'RAM26', 'RAM27', 'RAM28', 'RAM29', 'RAM30', 'RAM31', 'RAM32') and name=='trust_cdhashes':
            import desktop10
            expect=desktop10.check(result,expect)
        require(build[name] == expect, "Link contract " + name)
    require(
        sha(original / "linked/kernel.macho")
        == prior["kernel_sha256"]
        == progress26.R4_KERNEL,
        "base",
    )
    for path in [
        "pid1/init",
        "pid1/pid1-receipt.json",
        "tc/original-static-23g90.bundle",
    ]:
        require(sha(result / path) == sha(original / path), "Changed userland or cache")
    kernel = lab / "kernel"
    for name in UNITS+(('kern_exit','sys_generic') if obj.get('ram_trace_profile') in ('RAM10', 'RAM11', 'RAM12', 'RAM13', 'RAM14', 'RAM15', 'RAM16', 'RAM17', 'RAM18', 'RAM19', 'RAM20', 'RAM21', 'RAM22', 'RAM23', 'RAM24', 'RAM25', 'RAM26', 'RAM27', 'RAM28', 'RAM29', 'RAM30', 'RAM31', 'RAM32') else ()):
        recipe = obj_path(kernel, name)
        require(
            sha(recipe) == obj[name]["recipe"]
            and sha(recipe.with_suffix("")) == obj[name]["baseline"]
            and obj[name]["baseline"] != obj[name]["diagnostic"],
            "baseline object " + name,
        )
    require(
        sha(kernel / "board-objs/1233-ZornUfsCore26.cpo")
        == obj["ufs"]["baseline"]
        != obj["ufs"]["diagnostic"],
        "UFS baseline",
    )
    f = result / "linked/kernel.macho"
    require(sha(f) == build["kernel_sha256"] != prior["kernel_sha256"], "R10 image")
    symbols = subprocess.check_output(["xcrun", "nm", "-n", f], text=True)
    for label in [
        "_nx9_match_bits",
        "_nx9_observe",
        "_nx9_loader_point",
        "_zorn26_prepare_session_directories",
        "_nx7_validate",
        "_nx7_get",
        "_nx7_report_registration",
        "_zbm_decompress",
        "_libdeflate_zlib_decompress_ex",
        "_nx5_progress",
        "_nx5_pid1_enter",
        "_nx6_emit",
        "_nx6_start",
        "_zorn26_platform_trial_start",
        "_zorn26_boot_stage328",
        "_zornVerifyRootReadPolicy26",
        "_zorn26SignedNativeRootMatches",
        "_zorn26_admit_writable_ramblock",
    ]:
        require(
            any(line.endswith(" " + label) for line in symbols.splitlines()),
            "Missing " + label,
        )
    require("_nx8_prepare_var_owner" not in symbols, "do not repeat R8 repair")
    require(
        "_nx26_require_security" not in symbols
        and "_nx26_started_extensions" not in symbols,
        "unexpected experimental prelink object",
    )
    data = f.read_bytes()
    require(
        all(
            p in data
            for p in (
                b"/usr/libexec/watchdogd",
                b"/usr/libexec/installd",
                b"/usr/libexec/lsd",
            )
        ),
        "service paths not found",
    )
    require(
        b"RECOVERY IN 90S" not in data and b"NX R10: PANIC" in data, "terminal policy"
    )
    require(
        bytes.fromhex(obj["trial_id"]) in data and b"staged_system_apps\x00" in data,
        "R10 identity/source missing",
    )
    return build["kernel_sha256"]
