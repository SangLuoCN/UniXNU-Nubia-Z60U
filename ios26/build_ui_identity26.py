"""Build the R10 Upgrade/Wallpaper phone-idiom candidate on the internal disk."""

import argparse
import json
import os
from pathlib import Path

import audit_trial26
import migration26
import test_ui_identity26
import timeout26
import trial26
from firmware26 import require


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", type=Path, default=Path(__file__).resolve().parents[3])
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    os.umask(0o077)
    base, work, out = args.workspace.resolve(), args.work.resolve(), args.output.resolve()
    isolated = base / ".local-build/nx26/r10-migration1/ui-identity1"
    require(work.is_relative_to(isolated) and out.is_relative_to(isolated),
            "Use the isolated internal UI build directory")
    require(not out.exists(), "Fresh output required")
    os.environ["PATH"] = str(base / ".local-build/mtools-4.0.49") + os.pathsep + os.environ["PATH"]
    test_ui_identity26.main(base)
    if not (work / "progress/linked").exists():
        timeout26.recompile(base, work, migration_resume=True)
    migration26.check_kernel(base, work / "progress")
    timeout26.check_kernel(base / "references/UniXNU-zorn", base / ".local-build/nx26", work / "progress")
    firmware = base / ".local-build/nx26/r10/final"
    for name in ("core", "uefi"):
        link = work / name
        if not link.exists():
            link.symlink_to(firmware / name, target_is_directory=True)
        require(link.samefile(firmware / name), "Unexpected firmware source")
    trial26.build(base, work, out, False, "R10", no_timeout=True, network_identity=True,
                  migration_resume=True, ui_identity=True)
    result = audit_trial26.audit(base, work, out, "R10", no_timeout=True, network_identity=True,
                                 migration_resume=True, ui_identity=True)
    (out / "checks/independent-audit.json").write_text(json.dumps(result, indent=2) + "\n")
    print("PASS UI identity candidate and independent audit", out, flush=True)


if __name__ == "__main__":
    main()
