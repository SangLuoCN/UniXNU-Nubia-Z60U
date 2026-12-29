"""Regenerate a release-pinned input fixture for the stock XnuPrelink host matcher."""
import json
from pathlib import Path
import sys
import abi26
import exports23g90
import inputs
import native_target26 as native
import reference26
import security26 as sc
from native_trust26 import check, digest


def generate(base, build, output):
    lab = base / ".local-build/nx26"
    kit = lab / "r11/official/kits/XnuPrelink"
    check(sc.firmware26.revision(kit) == native.PRELINK, "unapproved tool revision")
    sys.path.insert(0, str(kit))
    from fileset_match import match_images
    from kc_image import Image
    import fileset_match
    check(Path(fileset_match.__file__).resolve().parent == kit, "wrong matcher")
    receipt = native.load(build / "cross-check.json")
    status = native.load(build / "status.json")
    native_path = build / "native-link/linked/kernel.macho"
    source = native_path.read_bytes()
    ref = (lab/"r10/reference-lto/kernel/reference-16k.macho").read_bytes()
    check(sc.sha(source) == status["native_kernel_sha256"] and sc.sha(ref) == reference26.REFERENCE, "wrong kernel or reference")
    cache = Image(sc.original(lab,inputs.LOCK))
    image = Image(source)
    reference = Image(ref)
    closure,_ = sc.dependencies(cache)
    pairs = match_images(cache.data,source,reference_data=ref)
    check(pairs["reference_sha256"] == reference26.REFERENCE,"wrong reference")
    observations = {}
    sc.imports(cache,image,closure,pairs,observations=observations)
    exact = abi26.extend(cache,image,reference,pairs,observations[sc.AMFI])
    extra,control = exports23g90.compare(base,cache,image,reference,pairs,exact,observations)
    check(control == {k:v for k,v in receipt.items() if k!="replay"}, "independent checks differ")
    before = {int(key,16):int(v["native"],16) for group in ("functions","data")
              for key,v in pairs[group].items()}
    before.update({key:v["native"] for key,v in exact.items()})
    evidence = output/"fileset-23G90-nx721j-symbols.json"
    replay = exports23g90.confirm_with_kit(kit,cache,image,reference,extra,before,evidence_out=evidence)
    check(replay == receipt["replay"] and replay["fixture_sha256"]==digest(evidence),"fixture changed")
    summary = dict(verified_inputs=replay["kit_accepted"], cross_check=control["matching_previous"],
                   remaining_targets=control["final"]["unique_targets"], remaining_sites=control["final"]["total_sites"],
                   before_reviewed_block=len(exact), fixture_sha256=digest(evidence),
                   matcher_signature=replay["matcher_signature"], native_sha256=sc.sha(source),
                   additional_targets=control["additional_targets"],fully_linked=False)
    (output/"evidence.json").write_text(json.dumps(summary,indent=2)+"\n")
    return summary

if __name__=="__main__":
    print(generate(Path(__file__).resolve().parents[3],Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve()))
