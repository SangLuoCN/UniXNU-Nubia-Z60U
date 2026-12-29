"""Additional read-only comparison of the 23G90 exports shared by the three builds."""

import bisect
import hashlib
import itertools
import json
import plistlib
import subprocess
import sys
from collections import Counter

import reference26
import security26 as sc
from native_trust26 import check

ACCESSORS = (
    "_csblob_get_base_offset",
    "_csblob_get_size",
    "_csblob_get_addr",
    "_csblob_get_platform_binary",
)


def exports(image):
    (section,) = (s for s in image.sections if s["name"] == "__symbolsets")
    data = plistlib.loads(image.read(section["va"], section["size"]))
    return {
        s["SymbolName"]
        for group in data["SymbolsSets"]
        for s in group["Symbols"]
        if "SymbolName" in s
    }


def sequence(img, name):
    labels = [v for v, n in img.symbols().items() if name in n]
    check(len(labels) == 1, "ambiguous export " + name)
    return labels[0]


def block(img, expected=None):
    # Use exact, non-relocated bytes, a unique run and all five linker boundaries.
    # No normalization of pointer checks and no address deltas between builds.
    from kc_image import scan

    starts = sorted(img.function_starts())
    if expected is None:
        first = sequence(img, ACCESSORS[0])
        i = starts.index(first)
        check(
            [sequence(img, k) for k in ACCESSORS] == starts[i : i + 4],
            "different function order",
        )
        expected = tuple(
            img.read(a, b - a) for a, b in zip(starts[i : i + 4], starts[i + 1 : i + 5])
        )
    data = b"".join(expected)
    lengths = list(map(len, expected))
    check(all(n and n % 4 == 0 for n in lengths), "invalid function length")
    positions = []
    for seg in img.segments:
        if seg["name"] != "__TEXT_EXEC":
            continue
        pos = seg["fileoff"]
        end = pos + seg["filesize"]
        while (hit := img.data.find(data, pos, end)) != -1:
            pos = hit + 1
            addr = seg["va"] + hit - seg["fileoff"]
            i = bisect.bisect_left(starts, addr)
            sites = starts[i : i + 5]
            if (
                len(sites) != 5
                or sites[0] != addr
                or [b - a for a, b in itertools.pairwise(sites)] != lengths
            ):
                continue
            positions.append(sites[:4])
    check(len(positions) == 1, "no unique complete accessor block")
    sites = positions[0]
    for at, body in zip(sites, expected):
        calls, refs, _ = scan(body, at)
        check(not calls and not refs, "accessor depends on an external target")
    check(set(ACCESSORS) <= exports(img), "missing declared export")
    return sites, expected


def extend(cache, native, reference, pairs, calls):
    from kc_image import Image

    old = Image(cache.data, cache.entries["com.apple.kernel"][1])
    _src, body = block(reference)
    dst, target = block(native)
    check(body == target, "target instructions differ")
    donor, _ = block(old, body)
    anchor = pairs["functions"].get(hex(donor[-1]), {})
    check(
        anchor.get("how") in ("reference-symbol", "reviewed")
        and int(anchor["native"], 16) == dst[-1],
        "fourth function not independently matched",
    )
    to = {
        int(v["native"], 16)
        for group in ("functions", "data")
        for v in pairs[group].values()
    }
    used = {int(k, 16) for group in ("functions", "data") for k in pairs[group]}
    check(not set(dst[:3]) & to and not set(donor[:3]) & used, "conflicting binding")
    out = {}
    for k, v in enumerate(donor[:3]):
        check(v in calls, "not an AMFI dependency")
        out[v] = {
            "native": dst[k],
            "name": ACCESSORS[k],
            "sites": calls[v],
            "exact_sha256": hashlib.sha256(body[k]).hexdigest(),
        }
    return out


def audit(base, work, out):
    lab = base / ".local-build/nx26"
    sys.path.insert(0, str(lab / "UniXNU/kits/XnuPrelink"))
    from fileset_match import match_images
    from kc_image import Image

    raw = sc.original(
        lab,
        json.loads(
            (base / "Z60U-output/NX721J-iOS26.6.2/checks/ipsw-lock.json").read_bytes()
        ),
    )
    target = (lab / "r9b/final/progress/linked/kernel.macho").read_bytes()
    ref = (lab / "r10/reference-lto/kernel/reference-16k.macho").read_bytes()
    check(
        sc.sha(target) == sc.KERNEL and sc.sha(ref) == reference26.REFERENCE,
        "kernel provenance",
    )
    check(
        sc.firmware26.revision(lab / "UniXNU") == sc.firmware26.CORE_PIN, "kit mismatch"
    )
    subprocess.run(
        [
            "git",
            "-C",
            lab / "UniXNU",
            "diff",
            "--quiet",
            "HEAD",
            "--",
            "kits/XnuPrelink",
        ],
        check=True,
    )
    native = Image(target)
    cache = Image(raw)
    matches = match_images(raw, target, reference_data=ref)
    check(matches["reference_sha256"] == reference26.REFERENCE, "incorrect reference")
    closure, _ = sc.dependencies(cache)
    recorded = {}
    totals = sc.imports(cache, native, closure, matches, observations=recorded)
    original = json.loads(
        (base / "Z60U-output/NX721J-23G90-R10-host/reference-16k.json").read_bytes()
    )
    check(totals == original["components"], "base results do not reproduce")
    amfi = recorded[sc.AMFI]
    changes = extend(cache, native, Image(ref), matches, amfi)
    linked = {
        int(addr, 16) for group in ("functions", "data") for addr in matches[group]
    }
    remaining = amfi.keys() - linked - changes.keys()
    kernel = Image(cache.data, cache.entries["com.apple.kernel"][1])
    functions = set(kernel.function_starts())
    pending = Counter(
        "function_entry" if k in functions else kernel.section(k)["name"]
        for k in remaining
    )
    check(
        set(changes) <= amfi.keys()
        and len(remaining) + len(changes) == totals[sc.AMFI]["unmatched_targets"],
        "accounting",
    )
    # Verify the same identities exist in the isolated link without reusing R9B addresses.
    stage = (work / "native-link/linked/kernel.macho").read_bytes()
    linkrec = json.loads((work / "native-link/linked/build-manifest.json").read_bytes())
    check(sc.sha(stage) == linkrec["kernel_sha256"], "host link changed")
    _, other = block(Image(stage))
    check(block(native)[1] == other, "accessors changed after integration")
    public = [{k: v for k, v in e.items() if k != "native"} for e in changes.values()]
    result = {
        "baseline": totals[sc.AMFI],
        "remaining": dict(pending),
        "unmatched_targets": len(remaining),
        "unmatched_sites": sum(amfi[k] for k in remaining),
        "new_evidence": public,
        "same_block_on_isolated_link": True,
        "reference_sha256": sc.sha(ref),
        "native_sha256": sc.sha(target),
        "host_link_sha256": sc.sha(stage),
        "bootable": False,
    }
    (out / "accessors.json").write_text(json.dumps(result, indent=2) + "\n")
    print(result)
    return result


def unresolved_summary(original, observations, known):
    """Count each target once, retaining its independent component uses."""
    targets = {}
    for name, calls in observations.items():
        for target, count in calls.items():
            check(count > 0, "invalid import multiplicity")
            if target not in known:
                targets.setdefault(target, {})[name] = count
    starts = set(original.function_starts())
    kinds = Counter()
    by_group = {}
    for target, users in targets.items():
        section = original.section(target)
        kind = (
            "function_entry"
            if target in starts
            else (section["name"] if section else "unclassified")
        )
        kinds[kind] += 1
        key = tuple(sorted(users))
        counts = by_group.setdefault(key, Counter())
        counts["targets"] += 1
        counts["sites"] += sum(users.values())
    return {
        "unique_targets": len(targets),
        "component_targets": sum(map(len, targets.values())),
        "total_sites": sum(sum(v.values()) for v in targets.values()),
        "shared_targets": sum(len(v) > 1 for v in targets.values()),
        "kinds": dict(sorted(kinds.items())),
        "groups": [dict(users=list(k), **v) for k, v in sorted(by_group.items())],
    }


def integrated(base, work, out, *, group_targets=False):
    lab = base / ".local-build/nx26"
    sys.path.insert(0, str(lab / "UniXNU/kits/XnuPrelink"))
    from fileset_match import match_images
    from kc_image import Image

    ref = (lab / "r10/reference-lto/kernel/reference-16k.macho").read_bytes()
    donor = sc.original(
        lab,
        json.loads(
            (base / "Z60U-output/NX721J-iOS26.6.2/checks/ipsw-lock.json").read_bytes()
        ),
    )
    link = work / "native-link/linked"
    raw = (link / "kernel.macho").read_bytes()
    check(
        sc.sha(ref) == reference26.REFERENCE
        and sc.sha(raw)
        == json.loads((link / "build-manifest.json").read_bytes())["kernel_sha256"],
        "integration inputs",
    )
    native = Image(raw)
    cache = Image(donor)
    closure, _ = sc.dependencies(cache)
    layout = sc.inspect_layout(cache, native, closure)
    pairs = match_images(donor, raw, reference_data=ref)
    check(pairs["reference_sha256"] == reference26.REFERENCE, "integration reference")
    observations = {}
    before = sc.imports(cache, native, closure, pairs, observations=observations)
    matched = extend(cache, native, Image(ref), pairs, observations[sc.AMFI])
    known = {int(k, 16) for group in ("data", "functions") for k in pairs[group]}
    control = json.loads((out / "accessors.json").read_bytes())
    check(control["host_link_sha256"] == sc.sha(raw), "host link changed")
    check(
        control["new_evidence"]
        == [{k: v for k, v in e.items() if k != "native"} for e in matched.values()],
        "accessor comparison",
    )
    if group_targets:
        import exports23g90

        additions, cross = exports23g90.compare(
            base, cache, native, Image(ref), pairs, matched, observations
        )
        previous = {
            int(key, 16): int(value["native"], 16)
            for group in ("data", "functions")
            for key, value in pairs[group].items()
        }
        previous.update({key: value["native"] for key, value in matched.items()})
        cross["replay"] = exports23g90.confirm_with_kit(
            lab / "r11/official/kits/XnuPrelink",
            cache,
            native,
            Image(ref),
            additions,
            previous,
        )
        check(not matched.keys() & additions.keys(), "overlapping evidence")
        matched.update(additions)
        (out / "cross-check.json").write_text(json.dumps(cross, indent=2) + "\n")
    after = {}
    for name, calls in observations.items():
        left = calls.keys() - known - matched.keys()
        after[name] = {
            "scanned": len(calls),
            "unmatched": len(left),
            "unmatched_sites": sum(calls[k] for k in left),
        }
    # Keep mappings private. Reject even partial results as packaging input.
    result = {
        "host_kernel_sha256": sc.sha(raw),
        "donor_sha256": sc.sha(donor),
        "reference_sha256": sc.sha(ref),
        "scan": before,
        "after_verified_blocks": after,
        "layout": layout,
        "bootable": False,
        "merged": False,
        "packaged": False,
    }
    if group_targets:
        original = Image(donor, cache.entries["com.apple.kernel"][1])
        summary = unresolved_summary(original, observations, known | matched.keys())
        check(
            summary["component_targets"] == sum(v["unmatched"] for v in after.values())
            and summary["total_sites"]
            == sum(v["unmatched_sites"] for v in after.values()),
            "import totals disagree",
        )
        check(summary == cross["final"], "added target accounting")
        result["remaining"] = summary
    (out / "native-scan.json").write_text(json.dumps(result, indent=2) + "\n")
    print("Native group", after[sc.AMFI], flush=True)
    return result
