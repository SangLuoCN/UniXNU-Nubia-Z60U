"""Port board selectors and the inherited framebuffer without enabling device writes."""

import runpy
import subprocess
import tempfile
from pathlib import Path

import check_interrupts
from firmware26 import require

HERE = Path(__file__).resolve().parent
K80 = 'string_property(root,"compatible","xiaomi,zorn",true)'
NX = 'string_property(root,"compatible","zte,nx721j",true)'


def once(src, before, after):
    require(src.count(before) == 1, "Source drift: " + before)
    return src.replace(before, after)


def prepare_xnu(dest):
    # Keep platform startup and the real root hook. The separate K80
    # recording worker requests storage within the retained NX721J OS.
    file = dest / "xnu-src/iokit/Kernel/GenericARMPE.cpp"
    text = file.read_text()
    anchor = "    zorn26_platform_record_start(this);"
    note = "    // NX721J reserves the K80 recording LBA for the previous OS."
    if note not in text:
        file.write_text(once(text, anchor, note))
    else:
        require(anchor not in text, "K80 record callback still active")


def board_sources(ref, dest):
    base = ref / "native/ios26/board"
    trial = (base / "ZornPlatformTrial26.c").read_text()
    match = once(trial, K80, NX)
    require(match.replace(NX, K80) == trial, "Unexpected change to platform safety checks")
    path = dest / "NX721JPlatformTrial26.c"
    path.write_text(match)
    owner = (base / "ZornUfsOwner26.cpp").read_text()
    owner = once(
        owner,
        '#include "ZornStartupBrightness26.inc"',
        """#include <pexpert/pexpert.h>
extern "C" bool zorn26_platform_recovery_ready();
#include "NX721JVideo26.h" """.rstrip(),
    )
    owner = once(
        owner,
        'if (!zorn26_startup_dim10()) panic("K80 startup dim10 failed; independent recovery retained");',
        """// Retain the BF068_RM692H0 scanout set by the firmware. The K80 O11
    // DSI backlight transaction cannot be used with the NX721J panel.
    if (!zorn26_platform_recovery_ready() || !nx721jInheritedVideo(PE_state.video)) {
        IOLog("NX721J: recovery or inherited scanout unavailable, refusing root attachment\\n");
        return;
    }""",
    )
    (dest / "NX721JVideo26.h").write_bytes((HERE / "NX721JVideo26.h").read_bytes())
    target = dest / "NX721JUfsOwner26.cpp"
    target.write_text(owner)
    return {"ZornPlatformTrial26.c": path, "ZornUfsOwner26.cpp": target}


def test_selection(ref, blob):
    """Run the pure metadata part of the real platform predicate. No SMC, no trial boot."""
    original = (ref / "native/ios26/board/ZornPlatformTrial26.c").read_text()
    source = original[
        original.index("static bool string_property(") : original.index(
            '    PE_parse_boot_argn("zorn26_platform_trial"'
        )
    ]
    source = source.replace("bool zorn26_platform_trial_admit(void)", "static bool metadata(void)")
    require(
        '!string_property(chosen,"psci-method","smc",false))return false;' in source, "PSCI test drift"
    )
    source += "    return true;\n}\n"
    runpy.run_path(str(ref / "scripts/build-zorn-ios26-adt.py"))
    nodes = check_interrupts.nodes(blob, ref)
    root = nodes[""]["compatible"]
    method = nodes["/chosen"]["psci-method"]
    require(method == nodes["/psci"]["method"], "Inconsistent PSCI methods")

    def values(raw):
        return ",".join(str(v) for v in raw)

    base = (
        """#include <assert.h>
#include <stdbool.h>
#include <string.h>
typedef int DTEntry;
enum {kSuccess=0};
static const char compatible[]={"""
        + values(root)
        + """};
static const char smc[]={"""
        + values(method)
        + """};
static const char *id=compatible, *conduit=smc;
static unsigned length=sizeof(compatible);
static int SecureDTLookupEntry(int unused,const char *path,DTEntry *out) {
    if (!strcmp(path,"/")) *out=1;
    else if (!strcmp(path,"/chosen")) *out=2;
    else return -1;
    return kSuccess;
}
static int SecureDTGetProperty(int entry,const char *key,const void **v,unsigned *n){
    if(entry==1 && !strcmp(key,"compatible")) {*v=id;*n=length;return kSuccess;}
    if(entry==2 && !strcmp(key,"psci-method") && conduit) {*v=conduit;*n=4;return kSuccess;}
    return -1;
}
"""
    )
    with tempfile.TemporaryDirectory() as tmp:
        for i, code in enumerate([source, once(source, K80, NX)]):
            test = Path(tmp) / "check.c"
            exe = Path(tmp) / "check"
            test.write_text(
                base
                + code
                + """
int main(void) {
    assert(metadata()==EXPECTED);
    conduit=NULL; assert(!metadata());
    conduit="hvc"; assert(!metadata());
    conduit=smc; length--; assert(!metadata());
    id="zte,nx721j";length=strlen(id)+1;assert(!metadata());
    return 0;
}"""
            )
            subprocess.run(
                ["xcrun", "--sdk", "macosx", "clang", "-DEXPECTED=" + str(i), str(test), "-o", str(exe)],
                check=True,
            )
            subprocess.run([exe], check=True)
    print(
        "PASS platform metadata: K80 rejected NX721J, NX721J matched, missing or conflicting PSCI rejected"
    )


def touch_observers(ref, dest, owner):
    # Berlin-D uses GENI FIFO; no FT3683 GPI DMA or SMMU trial. Keep the
    # generic contact telemetry, without polling Redmi-specific MMIO.
    body = once(owner.read_text(), 'extern "C" void zorn26_touch_smmu_report363(uint32_t *);', "")
    body = once(body, "    uint32_t touch[7]{};\n    zorn26_touch_smmu_report363(touch);", "")
    begin = body.index("    char touchSummary[72];")
    end = body.index("    namespace Queue = ZornQueueAdmission397;", begin)
    require("ts371=" in body[begin:end], "Unexpected touch summary")
    body = (
        body[:begin]
        + """    char touchSummary[112];
    int touchLen=ZornTouchFormatTrialSnapshot26(touchSummary, sizeof(touchSummary));
    unsigned touchBytes=(touchLen>0 && unsigned(touchLen)<sizeof(touchSummary))?unsigned(touchLen):0;
"""
        + body[end:]
    )
    owner.write_text(body)
    ui = (ref / "native/ios26/board/ZornUiSceneService269.cpp").read_text()
    for line in (
        "zorn26_touch_smmu_report363(out + ZornManualWire313::TouchRoundTripStart);",
        "zorn26_touch_static_gpii362(out + ZornManualWire313::TouchGpiStart);",
        "zorn26_sample_apps_touch_smmu362(out + ZornManualWire313::TouchSmmuStart);",
    ):
        ui = once(ui, line, "// FT3683-only diagnostic is not applicable to Berlin-D.")
    path = dest / "NX721JUiSceneService269.cpp"
    path.write_text(ui)
    return path
