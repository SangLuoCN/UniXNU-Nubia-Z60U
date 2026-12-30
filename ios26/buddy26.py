"""Opt-in K80 persistent Buddy preference for the captured NX721J 23G90 state."""
import base64
from datetime import datetime
import hashlib
import json
import plistlib
import struct
from pathlib import Path

from firmware26 import require, sha

HERE = Path(__file__).resolve().parent
HEADER = "NX721JBuddyData26.h"
POLICY = "NX721JBuddyPolicy26.h"
PATH = "/private/var/mobile/Library/Preferences/com.apple.purplebuddy.plist"
# Only the five non-account settings from layout3. Keep the exact CF encoding,
# including its two separate true objects and sub-microsecond sentinel date.
ORIGINAL = base64.b64decode(
    "YnBsaXN0MDDVAQIDBAUGBwcJClxTZXR1cFZlcnNpb25fEBVTZXR1cEZpbmlzaGVkQWxsU3RlcHNZU2V0"
    "dXBEb25lXxATZGFlbW9uaXplTmVlZHNUb1J1bl8QGWxhc3RQcmVwYXJlTGF1bmNoU2VudGluZWwQCwkJ"
    "CKILDDNByGwFXaARIxAACBMgOEJYdHZ3eHl8hQAAAAAAAAEBAAAAAAAAAA0AAAAAAAAAAAAAAAAAAACH"
)
PIN = "c6243cc78cc437e3e99541346d6447a13553301e06aceaf5ab547f3803b31903"


def pair(ref, mode):
    require(mode in ("apply", "restore"), "Unknown Buddy mode")
    evidence = ref / "docs/evidence/k80-ios26-pid1-first-boot-23g90.json"
    settings = json.loads(evidence.read_text())["observations"]["setup_preferences"]
    require(settings.get("ForceNoBuddy") is True and
            all(settings[k] is True for k in ("SetupDone", "SetupFinishedAllSteps")),
            "K80 persistent setup profile changed")
    require(hashlib.sha256(ORIGINAL).hexdigest() == PIN, "Unexpected layout3 preference")
    original = plistlib.loads(ORIGINAL)
    require(original["SetupDone"] is True and original["SetupFinishedAllSteps"] is True
            and original["SetupVersion"] == 11 and original["daemonizeNeedsToRun"] is False
            and "ForceNoBuddy" not in original, "Not the completed 23G90 template")
    merged = dict(original, ForceNoBuddy=True)
    data = plistlib.dumps(merged, fmt=plistlib.FMT_BINARY)
    # plistlib decodes dates through datetime, which rounds to microseconds.
    stamp = ORIGINAL[124:133]
    require(stamp[0] == 0x33, "Changed CFDate layout")
    date = original["lastPrepareLaunchSentinel"][0]
    encoded = b"\x33" + struct.pack(">d", (date - datetime(2001, 1, 1)).total_seconds())
    require(data.count(encoded) == 1, "Ambiguous sentinel timestamp")
    data = data.replace(encoded, stamp)
    require(plistlib.loads(data) == merged and data.count(stamp) == 1, "Lossy Buddy merge")
    return (ORIGINAL, data) if mode == "apply" else (data, ORIGINAL)


def generate(ref, mode):
    before, after = pair(ref, mode)
    header = f'#define NX26_BUDDY_MODE "{mode}"\nstatic const char nx26BuddyPath[]="{PATH}";\n'
    for key, raw in (("Before", before), ("After", after)):
        header += f'static const unsigned char nx26Buddy{key}[]={{' + ", ".join(f"0x{x:02x}" for x in raw) + "};\n"
    receipt = dict(mode=mode, path=PATH, key="ForceNoBuddy", builder=sha(Path(__file__)),
                   policy=sha(HERE / POLICY), input_sha256=hashlib.sha256(before).hexdigest(),
                   output_sha256=hashlib.sha256(after).hexdigest(),
                   reference=sha(ref / "docs/evidence/k80-ios26-pid1-first-boot-23g90.json"),
                   hardware_validated=False)
    return header, receipt


def check(ref, result, mode):
    raw = (result / "linked/kernel.macho").read_bytes()
    marker = b"NX721J BUDDY "
    if not mode:
        require(marker not in raw and not (result / HEADER).exists(), "Unexpected Buddy policy")
        return None
    header, receipt = generate(ref, mode)
    require((result / HEADER).read_text() == header and sha(result / POLICY) == receipt["policy"]
            and marker + mode.encode() in raw and PATH.encode() in raw
            and all(blob in raw for blob in pair(ref, mode)), "Buddy kernel or source mismatch")
    return dict(receipt, kernel_sha256=sha(result / "linked/kernel.macho"))
