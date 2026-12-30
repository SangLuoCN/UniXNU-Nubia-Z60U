"""Package the measured CPU compositor compatibility candidate on the tested kernel."""
from pathlib import Path
import argparse
import json
import os
import shutil
import audit_trial26
import trial26
import test_surface_sync26
import surface_sync26
from firmware26 import require,sha


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--workspace',type=Path,default=Path(__file__).resolve().parents[3])
    p.add_argument('--work',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();os.umask(0o077)
    base,work,out=a.workspace.resolve(),a.work.resolve(),a.output.resolve()
    isolated=base/'.local-build/nx26/r10-migration1/surface-sync1'
    require(work.is_relative_to(isolated) and out.is_relative_to(isolated) and
            not work.exists() and not out.exists(),'Use fresh surface-sync paths')
    test_surface_sync26.main()
    source=base/'.local-build/nx26/r10-migration1/gpu-prepare1/build5/progress'
    old=base/'.local-build/nx26/r10-migration1/gpu-prepare1/NX721J-23G90-R10-gpu-irqfix1'
    require(sha(source/'linked/kernel.macho')=='3dec24b11b3c34b07591696d21aaa8005ce07911e8a0165f30f65ee4867e104b',
            'Source tested kernel changed')
    require(json.loads((old/'consumed.json').read_text())['sha256']==
            '2b83da46126cb163e29fd4ec3e8b6c5a9527b9edccf5cf44d78532523f17d9ff',
            'Require the consumed baseline that produced the compositor crash')
    proof=surface_sync26.verify(base,source/'linked/kernel.macho')
    work.mkdir(parents=True,exist_ok=False)
    shutil.copytree(source,work/'progress')
    firmware=base/'.local-build/nx26/r10/final'
    for name in ('core','uefi'):(work/name).symlink_to(firmware/name,target_is_directory=True)
    os.environ['PATH']=str(base/'.local-build/mtools-4.0.49')+os.pathsep+os.environ['PATH']
    flags=dict(no_timeout=True,network_identity=True,migration_resume=True,ui_identity=True,
               touch_gpio=True,metal_mount=True,gpu_prepare=True,surface_sync=True)
    trial26.build(base,work,out,False,'R10',**flags)
    (out/'checks/surface-sync-proof.json').write_text(json.dumps(proof,indent=2)+'\n')
    audit=audit_trial26.audit(base,work,out,'R10',**flags)
    require(audit['surface_sync_checked'],'Missing explicit compositor profile audit')
    (out/'checks/independent-audit.json').write_text(json.dumps(audit,indent=2)+'\n')
    current=json.loads((out/'boot/verified.json').read_text())
    previous=json.loads((old/'boot/verified.json').read_text())
    for key in ('kernel','components','trust','root_sha256','root_uuid'):
        require(current[key]==previous[key],'Unexpected baseline change '+key)
    for key,value in previous['fat_members'].items():
        if key!='kernel.macho.adt':require(current['fat_members'][key]==value,'Payload member changed '+key)
    require(current['args']==previous['args']+' exec_env=backboardd:CA_DISABLE_ASYNCHRONOUS=1',
            'Candidate is not the exact compositor-policy delta')
    comparison=dict(baseline_boot_sha256=previous['boot_sha256'],boot_sha256=current['boot_sha256'],
                    kernel_identical=True,root_and_trust_identical=True,
                    changed='backboardd exec environment plus fresh boot-local entropy',
                    environment='CA_DISABLE_ASYNCHRONOUS=1',gpu_preparation_conflict_unchanged=True,
                    hardware_verified=False)
    (out/'checks/surface-sync.json').write_text(json.dumps(comparison,indent=2)+'\n')
    print('PASS isolated compositor compatibility candidate and independent audit',out,flush=True)


if __name__=='__main__':main()
