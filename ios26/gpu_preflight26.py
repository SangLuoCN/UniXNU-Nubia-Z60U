"""Audit the NX721J GPU handoff; never starts a device or invents missing nodes."""
import argparse
import json
from pathlib import Path
import check_interrupts
from firmware26 import sha
REQUIRED=("/arm-io/gpu","/arm-io/gmu","/arm-io/gpucc","/gcc","/soc/rsc",
          "/command-db","/arm-io/gpu-smmu/gpu-qtb","/arm-io/kgsl-iommu","/gpu-bus-source")
SCM=b'qcom,scm-v1.1\0qcom,scm\0'


def topology(nodes):
    missing=[p for p in REQUIRED if p not in nodes]
    actual=nodes.get('/firmware/qcom_scm',{}).get('compatible',b'')
    return dict(missing_nodes=missing,scm_metadata_matches_consumer=actual==SCM,
                scm_compatible=actual.rstrip(b'\0').decode('ascii').split('\0'),
                ready=not missing and actual==SCM)


def inspect(base,adt):
    ref=base/'references/UniXNU-zorn'
    result=topology(check_interrupts.nodes(adt.read_bytes(),ref))
    kernel=base/'.local-build/nx26/kernel'
    trust=json.loads((kernel/'native-metal-r3/trust.json').read_text())
    root_source=(kernel/'xnu-src/iokit/Kernel/GenericARMPE.cpp').read_text()
    app=(ref/'native/ios26/board/ZornGen7AppIo26.cpp').read_text()
    transport=(kernel/'native-metal-r3/src/rust/backend-xnu-adreno/src/transport.rs').read_text()
    result.update(adt_sha256=sha(adt),plugin_architecture=trust['architecture'],
        plugin_sha256=sha(kernel/'native-metal-r3/NativeAdrenoMetal.bundle/NativeAdrenoMetal'),
        route3_has_no_turnip=trust['turnip_bytes']==0,
        direct_transport_source_present='ZornGen7AppIoService26' in transport and 'method::QUERY' in transport,
        native_endpoint_source_present='ZornGen7DirectApplicationIo' in app,
        root_owner_is_opt_in='zorn26_root_platform_start(this)' in root_source,
        gpu_boot_verified=False,metal_device_verified=False,frame_render_verified=False,
        status='topology-ready-host-only' if result['ready'] else 'blocked-before-GPU-start')
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--workspace',type=Path,default=Path(__file__).resolve().parents[3])
    p.add_argument('--adt',type=Path)
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--require-ready',action='store_true')
    a=p.parse_args();base=a.workspace.resolve();adt=a.adt or base/'.local-build/nx26/bound-root/kernel.macho.adt'
    result=inspect(base,adt)
    a.output.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result,indent=2))
    if a.require_ready and not result['ready']:raise SystemExit('GPU handoff incomplete; no activation authorized by this artifact')
if __name__=='__main__':main()
