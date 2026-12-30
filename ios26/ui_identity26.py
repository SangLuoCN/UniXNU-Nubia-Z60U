"""Apply the user-selected iPhone 17 Pro UI model, retaining NX721J hardware."""

import runpy
import struct

import check_interrupts
import k80_identity26 as k80
import sources
from firmware26 import require, revision, sha

HARDWARE_MODEL = b"Nubia Z60 Ultra NX721J\0"
REFERENCE_MODEL = b"iPhone18,1\0"
SYSTEM_MODEL = b"iPhone18,1\0"
MARKETING_MODEL = "iPhone 17 Pro"
HARDWARE_PROPERTY = "nx721j,hardware-model"
TARGET_TYPE = b"V53\0"
BUTTON_PROPERTIES = {
    "name": b"buttons\0",
    "compatible": b"buttons\0",
    "device_type": b"buttons\0",
    "button-names": b"hold\0voldown\0volup\0",
    "home-button-type": struct.pack("<I", 2),
}
ARTWORK_PROPERTIES = {
    "artwork-device-subtype": struct.pack("<I", 2622),
    "artwork-display-gamut": b"sRGB\0",
}


def properties(ref):
    require(revision(ref) == sources.K80, "UI identity reference changed")
    api = runpy.run_path(str(ref / "scripts/build-zorn-ios26-adt.py"))
    nodes = check_interrupts.nodes(api["build_adt"](api["DEFAULT_SPEC"]), ref)
    require(nodes[""]["model"] == REFERENCE_MODEL, "K80 reference system model differs")
    require(nodes[""]["target-type"] == TARGET_TYPE
            and all(nodes["/product"].get(k) == v for k, v in ARTWORK_PROPERTIES.items())
            and nodes["/buttons"] == BUTTON_PROPERTIES, "K80 phone layout differs")
    platform = (ref / "native/ios26/GenericARMPE.cpp").read_text()
    require("MobileGestalt settles for an iPod touch" in platform
            and "IODTPlatformExpert::getMachineName(name, maxLength)" in platform,
            "Machine-name consumer changed")
    return {"model": SYSTEM_MODEL, "target-type": TARGET_TYPE, HARDWARE_PROPERTY: HARDWARE_MODEL}


def layout_properties(ref):
    properties(ref)
    return {"/product": dict(ARTWORK_PROPERTIES), "/buttons": dict(BUTTON_PROPERTIES)}


def check_properties(ref, extra, original):
    expected = properties(ref)
    if "compatible" in extra:
        expected["compatible"] = k80.COMPATIBLE
    require(extra == expected and original.get("model") == HARDWARE_MODEL
            and HARDWARE_PROPERTY not in original and "target-type" not in original,
            "Unexpected UI identity replacement")


def check_layout(ref, props):
    expected = properties(ref)
    if k80.selected(props):
        k80.validate_props(ref,props)
        expected["compatible"] = k80.COMPATIBLE
    else:
        require(set(k80.STATUS).isdisjoint(props.get("/chosen",{})), "Status outside K80 profile")
    require(props.get("/") == expected, "Missing explicit phone profile")
    for path, extra in layout_properties(ref).items():
        require(all(props.get(path, {}).get(k) == v for k, v in extra.items()),
                "Incomplete phone layout: " + path)
    require(props["/buttons"] == BUTTON_PROPERTIES, "Unexpected phone buttons")


def receipt(ref, lab):
    # R10 still runs this original PID1 pre-launch preparation in CPU mode.
    # It invalidates both persistent MG cache paths before native launchd.
    overlay = lab / "kernel/xnu-src/EXTERNAL_HEADERS/zorn26/ZornMetalMount26.inc"
    text = overlay.read_text()
    cache_paths = [
        "/private/var/containers/Shared/SystemGroup/systemgroup.com.apple.mobilegestaltcache/Library/Caches/com.apple.MobileGestalt.plist",
        "/private/var/SystemGroup/systemgroup.com.apple.mobilegestaltcache/Library/Caches/com.apple.MobileGestalt.plist",
    ]
    require(all(text.count(path) == 1 for path in cache_paths), "MG reset paths changed")
    return {
        "mode": "NX721J-explicit-iPhone17Pro-UI-profile",
        "requested_marketing_model": MARKETING_MODEL,
        "requested_product_type": SYSTEM_MODEL.rstrip(b"\0").decode("ascii"),
        "os_model_recognition_verified": False,
        "reference": sources.K80,
        "reference_platform_sha256": sha(ref / "native/ios26/GenericARMPE.cpp"),
        "reference_adt_builder_sha256": sha(ref / "scripts/build-zorn-ios26-adt.py"),
        "properties": {k: v.rstrip(b"\0").decode("ascii") for k, v in properties(ref).items()},
        "layout": {"target_type": "V53", "home_button_type": 2,
                   "button_names": ["hold", "voldown", "volup"],
                   "artwork_device_subtype": 2622, "artwork_display_gamut": "sRGB"},
        "replaced_property": "/model",
        "previous_model": HARDWARE_MODEL.rstrip(b"\0").decode("ascii"),
        "hardware_compatible_preserved": True,
        "root_image_preserved": True,
        "existing_prelaunch_cache_reset_sha256": sha(overlay),
        "cache_reset_paths": cache_paths,
        "expected_wallpaper_resource": "/Library/Wallpaper/Collections/Collections~iphone.plist",
        "hardware_validated": False,
    }
