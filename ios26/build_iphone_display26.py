"""Build the user's explicit iPhone 17 Pro model and logical resolution candidate."""
from pathlib import Path
import argparse
import json
import os
import shutil
import audit_trial26
import common26
import surface_sync26
import test_iphone_display26
import test_goodix_profile26
import trial26
from firmware26 import require,sha


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--workspace',type=Path,default=Path(__file__).resolve().parents[3])
    p.add_argument('--work',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--buddy', choices=['apply', 'restore'], help='Exact 23G90 persistent setup preference change')
    p.add_argument('--isolated-seed',type=Path,help='Verified UniXNU 23G90 test seed directory')
    p.add_argument("--ram-trace",action="store_true",help="Persist isolated startup diagnostics in the reserved RAM1 window")
    p.add_argument("--k80-identity",action="store_true",help="Use iPhone18,1/V53AP profile and RAM2 trace")
    p.add_argument("--resume-cow",action="store_true",help="Read installed 23G90 Data with volatile copy-on-write")
    import p0_26
    p.add_argument('--display-firmware',type=Path,help='Isolated R10-scanout workspace')
    p.add_argument('--graphics',choices=list(p0_26.PROFILES),default='RAM10')
    a=p.parse_args();os.umask(0o077)
    require(a.graphics=='RAM10' or a.resume_cow,'Graphics requires volatile Data')
    with p0_26.build_profile(a.graphics):
        build(a)


def build(a):
    import p0_26
    base,work,out=a.workspace.resolve(),a.work.resolve(),a.output.resolve()
    isolated=base/'.local-build/nx26/r10-migration1/iphone-display1'
    require(work.is_relative_to(isolated) and out.is_relative_to(isolated) and
            not work.exists() and not out.exists(),'Use fresh iPhone display candidate paths')
    require(not a.k80_identity or a.ram_trace,"K80 identity requires RAM2 tracing")
    require(not a.resume_cow or (a.ram_trace and a.k80_identity and not a.buddy and not a.isolated_seed),
            "RAM3 COW requires the K80 diagnostic profile and no fresh seed")
    require(not a.ram_trace or a.isolated_seed or a.resume_cow,"Choose a trace Data source")
    require(not (a.buddy and a.isolated_seed),"Fresh Data and retained Buddy profiles are exclusive")
    if a.buddy:
        import test_buddy26
        test_buddy26.main(base)
    test_goodix_profile26.main()
    test_iphone_display26.main()
    os.environ['PATH']=str(base/'.local-build/mtools-4.0.49')+os.pathsep+os.environ['PATH']
    lab=base/'.local-build/nx26';ref=base/'references/UniXNU-zorn'
    original=base/'Z60U-output/NX721J-iOS26.6.2';result=work/'progress'
    result.mkdir(parents=True,exist_ok=False)
    for name in ('tc','pid1'):shutil.copytree(original/name,result/name)
    common26.link_audit(ref,lab,output=original,snapshots=base/'inputs/NX721J-R28-install',trace=result,
                        capture='R10',no_timeout=True,migration_resume=True,touch_gpio=True,
                        metal_mount=True,gpu_prepare=True,iphone_display=True,buddy=a.buddy,isolated_seed=a.isolated_seed,ram_trace=a.ram_trace,k80_identity=a.k80_identity)
    for name in ('no-timeout.json','migration-resume.json','touch-gpio.json','metal-mount.json',
                 'gpu-prepare.json','iphone-display.json'):
        p=result/name;r=json.loads(p.read_text());r['kernel_sha256']=sha(result/'linked/kernel.macho')
        p.write_text(json.dumps(r,indent=2)+'\n')
    firmware=lab/'r10/final'
    require(p0_26.handoff()==bool(a.display_firmware),'Unexpected display firmware selection')
    if p0_26.handoff():
        import scanout_handoff26
        firmware=a.display_firmware.resolve()
        require(firmware.is_relative_to(lab/'p0/handoff'),'Isolated NX firmware expected')
        scanout_handoff26.verify_build(firmware,firmware/'uefi/Build/nx721jPkg/DEBUG_CLANGPDB')
    for name in ('core','uefi'):(work/name).symlink_to(firmware/name,target_is_directory=True)
    flags=dict(no_timeout=True,network_identity=True,migration_resume=True,ui_identity=True,
               touch_gpio=True,metal_mount=True,gpu_prepare=True,surface_sync=not p0_26.snapshot(),iphone_display=True,buddy=a.buddy,isolated=bool(a.isolated_seed),ram_trace=a.ram_trace,k80_identity=a.k80_identity)
    proof=surface_sync26.verify(base,result/'linked/kernel.macho')
    trial26.build(base,work,out,False,'R10',**flags)
    (out/'checks/surface-sync-proof.json').write_text(json.dumps(proof,indent=2)+'\n')
    audit=audit_trial26.audit(base,work,out,'R10',**flags)
    require(audit['iphone_display_checked'] and audit['ui_identity_checked'],'Missing display identity audit')
    (out/'checks/independent-audit.json').write_text(json.dumps(audit,indent=2)+'\n')
    if p0_26.arguments():p0_26.archive(work,out)
    print('PASS requested iPhone 17 Pro / iPhone18,1 display and independent audit',out,flush=True)


if __name__=='__main__':main()
