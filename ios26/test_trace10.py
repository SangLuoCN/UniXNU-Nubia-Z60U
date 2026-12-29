"""R10 archive, media fence and timing tests. All block traffic stays in RAM."""

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from capture10 import ABS, HERE, REL, headers
from capture26 import swap
from read_trace26 import analyze, decode, load


def compile_test(src, exe):
    subprocess.run(
        [
            "xcrun",
            "clang++",
            "-std=c++17",
            "-O1",
            "-Wall",
            "-Wextra",
            "-Werror",
            "-fsanitize=address,undefined",
            src,
            "-o",
            exe,
        ],
        check=True,
    )


def harness():
    text = (HERE / "test_trace_store26.cpp").read_text()
    text = swap(
        text, "122167040+writes && lba<122167552", "122169600+writes && lba<122170112"
    )
    text = swap(
        text,
        "    assert(locked && !lun && n==1 && lba==NxTrace::Base+nx6Slot && nx6Slot<NxTrace::Count);",
        """    if(reads<512){
        assert(locked && !lun && n==1 && lba==122169600+reads && !writes && !nx6Slot);
        if(fault==2 || (fault==14 && reads==511))return 1;
        memcpy(dst,disk[reads],4096);
        if(++reads==512 && fault==15) disk[0][3]=1;
        return 0;
    }
    assert(locked && !lun && n==1 && lba==NxTrace::Base+nx6Slot && nx6Slot<NxTrace::Count);""",
    )
    text = swap(
        text,
        "    if(fault==6)disk[2][4]=1;",
        """    if(fault==6)disk[2][4]=1;
    if(fault==13)disk[511][4095]=1;
    NxMilestones::Schedule plan={};
    assert(plan.pollMs(0)==150);
    plan.observe(0xdc,1000000);
    assert(plan.pollMs(1000000)==5 && plan.pollMs(15999999)==5 && plan.pollMs(16000000)==150);
    plan.observe(0xdd,16500000);
    assert(plan.pollMs(16500000)==150);
    for(unsigned i=0;i<24;i++)assert(plan.flush(false,true));
    assert(!plan.flush(false,true) && plan.flush(true,true));""",
    )
    text = swap(
        text,
        "    else if(fault==6)assert(writes==2 && disk[2][4]==1);",
        """    else if(fault==6)assert(!writes && disk[2][4]==1);
    else if(fault==13)assert(!writes && disk[511][4095]==1);
    else if(fault==15)assert(!writes && disk[0][3]==1);""",
    )
    text = swap(
        text,
        "    nx6_emit(0xc0,0,0,0);",
        """    nx6_emit(0x160,0,0,0);
    nx6_emit(0x161,0,1,0);
    nx6_emit(0x162,0,2,0);
    nx6_emit(0xc0,0,0,0);""",
    )
    text = swap(
        text,
        "    f(nullptr,0);",
        """    nx6_emit(0xdc,0,0,0);
    nx6_emit(0xdd,0,0,0);
    f(nullptr,0);""",
    )
    text = swap(
        text,
        "static void IOSleep(unsigned ms){assert(!locked && rem>=ms*1000);rem-=ms*1000;}",
        """extern "C" void nx6_emit(unsigned,int,uint64_t,uint64_t);
static unsigned phase,was;
static void IOSleep(unsigned ms){
    assert(!locked && rem>=ms*1000);
    rem-=ms*1000;
    if(ms==5 && phase<8){
        if(phase)assert(writes==was+1);
        was=writes;
        if(phase<7){
            nx6_emit(0x120,0,phase+1,0);
            nx6_emit(0x121,0,phase+1,0);
        }
        ++phase;
    }
}""",
    )
    return swap(
        text,
        "checks==writes && reads==2*writes && nxFirst==5967",
        "checks==writes+1 && reads==512+2*writes && nxFirst==5986 && phase==8",
    )


def test(folder):
    v = load(folder / "boot/verified.json")
    tid = bytes.fromhex(v["trace"]["trial_id"])
    assert (
        v["trial_revision"] == "R10"
        and v["trace"]["absolute_lba"] == ABS
        and v["trace"]["relative_lba"] == REL
    )
    names = load(folder / "checks/staging.json")["bundles"]
    with tempfile.TemporaryDirectory() as tmp:
        d = Path(tmp)
        headers(d)
        shutil.copyfile(HERE / "test_terminal9.cpp", d / "terminal.cpp")
        compile_test(d / "terminal.cpp", d / "terminal")
        subprocess.run([d / "terminal"], check=True)
        (d / "test.cpp").write_text(harness())
        exe = d / "test"
        compile_test(d / "test.cpp", exe)
        for i in range(1, 16):
            subprocess.run([exe, str(i), tid.hex()], check=True)
        log = subprocess.check_output([exe, "0", tid.hex()])
        r = decode(log, tid, names, "R10")
        assert (
            r["status"] == "closed" and r["dropped"] == 0 and len(r["events"]) == 5986
        )
        summary = analyze(r, d)
        assert (
            len(summary["service_activation"]) == 14
            and len(summary["startup_checkpoints"]) == 3
        )
        assert summary["copied_files"] == 5961
        assert [
            e["service"] for e in summary["service_activation"] if e["code"] == "121"
        ] == [
            "usermanagerd",
            "SpringBoard",
            "backboardd",
            "launchd_cache_loader",
            "watchdogd",
            "installd",
            "lsd",
        ]
        assert not decode(log, bytes(16), names, "R10")["events"]
        for rev in ["R6", "R7", "R8", "R9"]:
            assert not decode(log, tid, names, rev)["events"]
        bad = bytearray(log)
        bad[8195] ^= 2
        assert decode(bad, tid, names, "R10")["valid_frames"] == 2
        print(
            "PASS R10 isolated 512-page preflight, blank check before use, readback and 15 faults"
        )
        print(
            "PASS 131072 command mutations rejected, stale and corrupt frames refused"
        )
        print(
            "PASS 5961 simulated file receipts, 7 service pairs and 3 startup checkpoints, no dropped events"
        )
        print(
            "PASS 5 ms polling for 15 s after launchd, prompt service batches and 24-page bound"
        )
        print(
            "PASS timer boundaries, early terminal, unchanged passive matching and titles"
        )


if __name__ == "__main__":
    test(Path(sys.argv[1]))
