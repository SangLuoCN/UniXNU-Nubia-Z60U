"""Explicit installed-root mode without a session deadline; retain the real WDT."""

import ast
import hashlib
import inspect
import json
import runpy
import shutil
import subprocess
import tempfile
from pathlib import Path

import capture10
import platform26
from firmware26 import require, sha

HERE = Path(__file__).resolve().parent
OBJECT = "1302-ZornPlatformTrial26.o"


def source(ref):
    text = (ref / "native/ios26/board/ZornPlatformTrial26.c").read_text()
    text = platform26.once(text, platform26.K80, platform26.NX)
    changes = [
        ("static uint64_t finish_counter;", "static uint64_t finish_counter;\nstatic bool unlimited_session;"),
        ('seconds<(disk?30:1) || seconds>(disk?1200:30))return false;',
         '(!(disk==1 && seconds==0) && (seconds<(disk?30:1) || seconds>(disk?1200:30))))return false;'),
        ('    while(__builtin_arm_rsr64("CNTPCT_EL0")<finish_counter){',
         '    while(unlimited_session || __builtin_arm_rsr64("CNTPCT_EL0")<finish_counter){'),
        ('if(now>=finish_counter || wdt(0x86000007u,0,0).status)',
         'if((!unlimited_session && now>=finish_counter) || wdt(0x86000007u,0,0).status)'),
        ('if(now>=finish_counter)break;', 'if(!unlimited_session && now>=finish_counter)break;'),
        ('    finish_counter=now+hz*(unsigned)seconds;',
         '    unlimited_session=disk==1 && seconds==0;\n    finish_counter=unlimited_session?UINT64_MAX:now+hz*(unsigned)seconds;'),
        ('    zorn26_platform_terminal_init(finish_counter);',
         '    zorn26_platform_terminal_init(unlimited_session?0:finish_counter);'),
        ('        __builtin_arm_rsr64("CNTPCT_EL0") < finish_counter;',
         '        (unlimited_session || __builtin_arm_rsr64("CNTPCT_EL0") < finish_counter);'),
        ('    const uint64_t now = __builtin_arm_rsr64("CNTPCT_EL0");',
         '    // Rolling per-operation budget; no absolute session expiry.\n    if (unlimited_session) return 1200000000ull;\n    const uint64_t now = __builtin_arm_rsr64("CNTPCT_EL0");'),
    ]
    for old, new in changes:
        text = platform26.once(text, old, new)
    return text


def compiler(ref, kernel, extra_flags=()):
    """Use the exact pinned upstream build_one without running other stages."""
    api = runpy.run_path(str(ref / "scripts/build-zorn-ios26-kernel.py"))
    stage = api["stage_board"]
    parsed = ast.parse(inspect.getsource(stage))
    node, = [n for n in parsed.body[0].body if isinstance(n, ast.FunctionDef) and n.name == "build_one"]
    unit, = [u for u in json.loads((kernel / "nx-board-compile.json").read_bytes())["units"]
             if u["output"] == OBJECT]
    unit=dict(unit,flags=list(unit.get('flags',[]))+list(extra_flags))
    sdk = api["detect_sdk"](None)
    exp = kernel / "obj26/EXPORT_HDRS"
    inc = api["detect_clang_resource_include"]()
    env = dict(stage.__globals__)
    env.update(out_dir=kernel, xnu_src=kernel / "xnu-src", objroot=kernel / "obj26",
               unixnu=kernel.parent / "UniXNU", sdk=sdk, gen_dev_dir=kernel / "nx-headers",
               gen_fw_dir=kernel / "gen-fw-headers", vr_dir=kernel / "verified-root-policy",
               compat_hdr=ref.parent / "UniXNU-Nubia-Z60U/out/nx721j-23g90/sources/hakios-arm64e-dada/base/xnu-deps/hostinc/xnu_clang_compat.h",
               base_exp_incs=[v for sub in ("iokit", "osfmk", "bsd", "libkern", "pexpert", "security")
                              for v in ("-I", str(exp / sub))],
               base_xnu_incs=["-I", str(kernel / "xnu-src/EXTERNAL_HEADERS"), "-I", str(kernel / "xnu-src/iokit"),
                              "-I", str(kernel / "kernel-support/include"), "-I", str(inc),
                              "-idirafter", str(sdk / "usr/include")])
    exec(compile(ast.Module(body=[node], type_ignores=[]), "<pinned-board-compiler>", "exec"), env)

    def compile_one(src, output, log, *, extra_flags=()):
        env.update(board_out=output.parent, logs=log)
        log.mkdir(exist_ok=True)
        name, rc, err = env["build_one"](dict(unit, source=str(src), output=output.name,
            flags=[*unit.get('flags', []), *extra_flags]))
        require(rc == 0, "Trial compile failed: " + err[-2000:])

    return compile_one


def compile_trial(ref, kernel, dest, report):
    build = compiler(ref, kernel)
    baseline = kernel / "board-objs" / OBJECT
    generated = kernel / "NX721JPlatformTrial26.c"
    expected = platform26.once((ref / "native/ios26/board/ZornPlatformTrial26.c").read_text(),
                              platform26.K80, platform26.NX)
    require(generated.read_text() == expected, "Platform baseline source drift")
    with tempfile.TemporaryDirectory(dir=report) as tmp:
        tmp = Path(tmp)
        build(generated, tmp / "baseline.o", tmp / "logs")
        require(sha(tmp / "baseline.o") == sha(baseline), "Platform baseline is not byte-exact")
        changed = tmp / "NX721JPlatformTrial26.c"
        changed.write_text(source(ref))
        output = dest / "board-objs" / OBJECT
        build(changed, output, tmp / "logs")
        require(sha(output) != sha(baseline), "Platform object unchanged")
        receipt = dict(mode="installed-root-no-session-deadline", seconds=0,
                       builder=sha(Path(__file__)), source=hashlib.sha256(source(ref).encode()).hexdigest(),
                       baseline=sha(baseline), object=sha(output), watchdog_pet_seconds=10,
                       watchdog_bark_ms=45000, watchdog_bite_ms=55000,
                       panic_reset_preserved=True)
    (report / "no-timeout.json").write_text(json.dumps(receipt, indent=2) + "\n")
    print("PASS byte-exact platform baseline; rebuilt with no session deadline, WDT retained", flush=True)


def check_kernel(ref, lab, result):
    receipt = json.loads((result / "no-timeout.json").read_bytes())
    require(receipt["seconds"] == 0 and receipt["builder"] == sha(Path(__file__))
            and receipt["baseline"] == sha(lab / "kernel/board-objs" / OBJECT)
            and receipt["source"] == hashlib.sha256(source(ref).encode()).hexdigest()
            and receipt["kernel_sha256"] == sha(result / "linked/kernel.macho")
            and receipt["object"] != receipt["baseline"], "Unlimited policy receipt drift")
    return receipt


def recompile(base, ws, migration_resume=False):
    import common26

    lab = base / ".local-build/nx26"
    ref = base / "references/UniXNU-zorn"
    original = base / "Z60U-output/NX721J-iOS26.6.2"
    result = ws / "progress"
    result.mkdir(parents=True, exist_ok=False)
    for item in ("tc", "pid1"):
        shutil.copytree(original / item, result / item)
    common26.link_audit(ref, lab, output=original, snapshots=base / "inputs/NX721J-R28-install",
                       trace=result, capture="R10", no_timeout=True, migration_resume=migration_resume)
    receipt = json.loads((result / "no-timeout.json").read_bytes())
    receipt["kernel_sha256"] = sha(result / "linked/kernel.macho")
    (result / "no-timeout.json").write_text(json.dumps(receipt, indent=2) + "\n")
    if migration_resume:
        migration = json.loads((result / "migration-resume.json").read_bytes())
        migration["kernel_sha256"] = sha(result / "linked/kernel.macho")
        (result / "migration-resume.json").write_text(json.dumps(migration, indent=2) + chr(10))
    capture10.check_kernel(result, original, lab)
    check_kernel(ref, lab, result)
    return result
