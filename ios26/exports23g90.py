"""Check independent, release-pinned names for shared XNU exports on the host."""

import json
import subprocess
from pathlib import Path

import abi26
import security26 as sc
from native_trust26 import check, digest

REVISION = "86fb028d64090f9e534c4eaeb060e21a94cdf1e6"
TABLE = "tools/usb-bind-23G90.json"
SHA = "f2b9c326bb3b104634d8fa107b4c954b93eb5c6324f8ac3536d889818a47f678"


def read_table(base):
    repo = base / "hackios-redmi-k90-annibale/hackios-xnu-kernel"
    src = subprocess.check_output(["git", "-C", repo, "show", REVISION + ":" + TABLE])
    check(
        sc.sha(src) == SHA and (repo / TABLE).read_bytes() == src,
        "cross-check table differs",
    )
    return json.loads(src)


def reference_targets(cache, original, table):
    from fileset_emit import inside
    from kc_image import Image

    check(
        table["ios_build"] == "23G90"
        and table["kc_sha256"] == sc.KC == sc.sha(cache.data)
        and table["kc_bytes"] == len(cache.data)
        and table["format_version"] == 1,
        "kernelcache mismatch",
    )
    names = {int(a, 16): v for a, v in table["kernel_targets"].items()}
    check(len(names) == len(set(names.values())) == 448, "duplicate exported identity")
    origins = {i["bundle_id"] for i in table["kexts"]}
    check(len(origins) == 4, "USB provenance incomplete")
    spans = [
        r
        for name in origins
        for r in Image(cache.data, cache.entries[name][1]).mapped()
    ]
    ranges = original.mapped()
    observed = {
        v[0]
        for k, v in cache.fixups().items()
        if inside(spans, k) and inside(ranges, v[0])
    }
    check(
        observed == names.keys(),
        "named target set differs from the actual four USB components",
    )
    return names


def check_overlap(proposed, established):
    known = proposed.keys() & established.keys()
    check(
        all(proposed[k] == established[k] for k in known),
        "independent identities disagree",
    )
    check(len(set(proposed.values())) == len(proposed), "nonunique destination")
    check(
        not (
            {proposed[k] for k in proposed.keys() - known} & set(established.values())
        ),
        "destination already claimed",
    )
    return len(known)


def compare(base, cache, native, reference, pairs, checked, observations):
    from fileset_names import external_definitions
    from kc_image import Image

    original = Image(cache.data, cache.entries["com.apple.kernel"][1])
    identities = reference_targets(cache, original, read_table(base))
    established = {
        int(k, 16): int(v["native"], 16)
        for group in ("functions", "data")
        for k, v in pairs[group].items()
    }
    established.update({a: v["native"] for a, v in checked.items()})
    reference_defs = external_definitions(reference)
    native_defs = external_definitions(native)
    exports = abi26.exports(original) & abi26.exports(native) & abi26.exports(reference)
    starts = [set(im.function_starts()) for im in (original, reference, native)]
    proposal = {}
    for orig, name in identities.items():
        check(
            name in native_defs and name in reference_defs, "ambiguous symbol " + name
        )
        ref, dst = reference_defs[name], native_defs[name]
        locations = (orig, ref, dst)
        sections = [
            im.section(v) for im, v in zip((original, reference, native), locations)
        ]
        check(
            all(sections) and len({s["name"] for s in sections}) == 1,
            "section mismatch " + name,
        )
        is_function = sections[0]["name"] in ("__text", "__hib_text")
        check(
            all((v in bounds) == is_function for v, bounds in zip(locations, starts)),
            "inconsistent function boundary " + name,
        )
        proposal[orig] = dst
    common = check_overlap(proposal, established)
    check(common >= 434, "insufficient agreement with the independent linker")
    selected = set().union(*(c.keys() for c in observations.values()))
    additions = {}
    for key in sorted((selected & proposal.keys()) - established.keys()):
        name = identities[key]
        check(name in exports, "not exported by all three builds: " + name)
        additions[key] = {
            "name": name,
            "native": proposal[key],
            "sites": sum(row[key] for row in observations.values()),
            "amfi_sites": observations[sc.AMFI][key],
        }
    report = {
        "revision": REVISION,
        "table_sha256": SHA,
        "source": TABLE,
        "exact_kernelcache_sha256": sc.KC,
        "identity_count": len(identities),
        "matching_previous": common,
        "conflicts": 0,
        "additional_targets": len(additions),
        "additional_sites": sum(x["sites"] for x in additions.values()),
        "evidence": [
            {k: v for k, v in row.items() if k != "native"}
            for row in additions.values()
        ],
        "before": abi26.unresolved_summary(original, observations, established.keys()),
        "final": abi26.unresolved_summary(
            original, observations, established.keys() | additions.keys()
        ),
        "link_applied": False,
        "device_verified": False,
    }
    return additions, report


def confirm_with_kit(kit, cache, native, reference, additions, baseline, *, evidence_out=None):
    """Replay the official matcher on an isolated copy. Do not export a partial map."""
    import bisect
    import shutil
    import sys
    import tempfile

    from kc_image import Image

    original = Image(cache.data, cache.entries["com.apple.kernel"][1])
    starts = sorted(original.function_starts())
    fixture = {
        "inputs": {"kernelcache_sha256": sc.KC, "entry": "com.apple.kernel"},
        "functions": [],
        "data": [],
    }
    for target, row in sorted(additions.items()):
        record = {
            "original": hex(target),
            "native_symbol": row["name"],
            "evidence": f"23G90 USB exported identity, source {SHA}, two local definitions checked",
        }
        i = bisect.bisect_left(starts, target)
        if i < len(starts) and starts[i] == target:
            check(i + 1 < len(starts), "function extent unknown")
            length = starts[i + 1] - target
            record.update(
                original_size=length,
                original_sha256=sc.sha(original.read(target, length)),
            )
            fixture["functions"].append(record)
        else:
            check(
                original.section(target)["name"] == "__const", "unexpected data section"
            )
            fixture["data"].append(record)
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        for f in kit.glob("*.py"):
            shutil.copyfile(f, tmp / f.name)
        shutil.copytree(kit / "fixtures", tmp / "fixtures")
        record_path = tmp / "fixtures/fileset-23G90-nx721j-symbols.json"
        with record_path.open("x") as dest:
            json.dump(fixture, dest, sort_keys=True)
        # Pass the three immutable inputs through a pipe, avoiding duplicate
        # copies of the kernels on small work volumes.
        images = (cache.data, native.data, reference.data)
        # Keep the staged fixtures out of the project's normal import path.
        subprocess.run(
            [
                sys.executable,
                "-I",
                "-B",
                "-c",
                """import sys, json
from pathlib import Path
sys.path.insert(0, str(Path.cwd()))
import fileset_match as fm
from fileset_names import expected_signature
from fileset_emit import validate_map
src,native,ref = [sys.stdin.buffer.read(int(n)) for n in sys.argv[1:]]
if sys.stdin.buffer.read(1):
    raise ValueError("unexpected input after kernel data")
pairs=fm.match_images(src,native,reference_data=ref)
validate_map(src,native,pairs)
if pairs["matcher_signature"] != expected_signature(pairs):
    raise ValueError("reviewed evidence signature mismatch")
Path("pairs.json").write_text(json.dumps(pairs))
""",
                *(str(len(data)) for data in images),
            ],
            cwd=tmp,
            input=b"".join(images),
            check=True,
        )
        result = json.loads((tmp / "pairs.json").read_bytes())
        new = {
            int(k, 16): int(v["native"], 16)
            for kind in ("functions", "data")
            for k, v in result[kind].items()
        }
        for key, entry in additions.items():
            check(
                new.get(key) == entry["native"],
                "kit rejected exported identity " + entry["name"],
            )
        changes = sum(
            new.get(key) != value for key, value in baseline.items() if key in new
        )
        check(not changes, "reviewed inputs changed a previous identity")
        if evidence_out is not None:
            # Only reviewed inputs, never the tool's inferred address map.
            with evidence_out.open("xb") as output:
                output.write(record_path.read_bytes())
        return {
            "kit_accepted": len(additions),
            "prior_binding_disagreements": changes,
            "other_matcher_conflicts": result["stats"]["conflicts"],
            "matcher_signature": result["matcher_signature"],
            "fixture_sha256": digest(record_path),
        }
