"""Build the explicit NX721J GPU preparation diagnostic, without GPU runtime activation."""
import argparse
import json
import os
import shutil
from pathlib import Path
import audit_trial26
import capture10
import common26
import migration26
import test_touch_gpio26
import test_ui_identity26
import timeout26
import touch_gpio26
import trial26
from firmware26 import require,sha


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace",type=Path,default=Path(__file__).resolve().parents[3])
    parser.add_argument("--work",type=Path,required=True)
    parser.add_argument("--output",type=Path,required=True)
    a=parser.parse_args();os.umask(0o077)
    base,work,out=a.workspace.resolve(),a.work.resolve(),a.output.resolve()
    isolated=base/".local-build/nx26/r10-migration1/gpu-prepare1"
    require(work.is_relative_to(isolated) and out.is_relative_to(isolated) and not out.exists(),"Use fresh internal touch workspace")
    os.environ["PATH"]=str(base/".local-build/mtools-4.0.49")+os.pathsep+os.environ["PATH"]
    test_touch_gpio26.main();test_ui_identity26.main(base);touch_gpio26.board_evidence(base)
    lab=base/".local-build/nx26";ref=base/"references/UniXNU-zorn"
    result=work/"progress";original=base/"Z60U-output/NX721J-iOS26.6.2"
    if not (result/"linked").exists():
        result.mkdir(parents=True,exist_ok=False)
        for item in ("tc","pid1"):shutil.copytree(original/item,result/item)
        common26.link_audit(ref,lab,output=original,snapshots=base/"inputs/NX721J-R28-install",
                            trace=result,capture="R10",no_timeout=True,migration_resume=True,touch_gpio=True,metal_mount=True,gpu_prepare=True)
        for name in ("no-timeout.json","migration-resume.json","touch-gpio.json","metal-mount.json","gpu-prepare.json"):
            p=result/name;record=json.loads(p.read_text());record["kernel_sha256"]=sha(result/"linked/kernel.macho")
            p.write_text(json.dumps(record,indent=2)+"\n")
    capture10.check_kernel(result,original,lab);migration26.check_kernel(base,result)
    timeout26.check_kernel(ref,lab,result);touch_gpio26.check_kernel(base,result)
    import metal_mount26
    metal_mount26.check_kernel(base,result)
    import gpu_prepare26
    gpu_prepare26.check_kernel(base,result)
    firmware=lab/"r10/final"
    for name in ("core","uefi"):
        link=work/name
        if not link.exists():link.symlink_to(firmware/name,target_is_directory=True)
        require(link.samefile(firmware/name),"Firmware source drift")
    trial26.build(base,work,out,False,"R10",no_timeout=True,network_identity=True,
                  migration_resume=True,ui_identity=True,touch_gpio=True,metal_mount=True,gpu_prepare=True)
    audit=audit_trial26.audit(base,work,out,"R10",no_timeout=True,network_identity=True,
                              migration_resume=True,ui_identity=True,touch_gpio=True,metal_mount=True,gpu_prepare=True)
    (out/"checks/independent-audit.json").write_text(json.dumps(audit,indent=2)+"\n")
    print("PASS NX721J touch runtime candidate and independent audit",out,flush=True)


if __name__=="__main__":main()
