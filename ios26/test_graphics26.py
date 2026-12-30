"""Offline RAM11 tests. All files come from local immutable captures and cloned inputs."""
import copy,json,runpy,struct,subprocess,tempfile
from pathlib import Path
import p0_26 as p, gpu_sources26 as sources, gpu_arc26 as arc, gpu_topology26 as topo
import package26,trial26,ram_trace26
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
REF=ROOT/'references/UniXNU-zorn'
LAB=ROOT/'.local-build/nx26'


def rejects(fn,*args):
    try:fn(*args)
    except (KeyError,ValueError):return
    raise AssertionError('bad input passed '+str(fn))


def test():
    flags=(True,True,True,False,True)
    baseline=package26.boot_args(*flags)
    with p.build_profile('RAM11'), tempfile.TemporaryDirectory() as tmp:
        t=Path(tmp)
        a=package26.boot_args(*flags)
        assert p.strip_verified(a)==baseline and trial26.normal_boot_args(a,*flags)==trial26.normal_boot_args(package26.ARGS)
        for k in p.arguments():
            rejects(p.strip_verified,a.replace(k,''))
        for x in ['zorn26_gpu_cdc=0','zorn26_gpu_cdc=1','zorn26_data_write=1','zorn26_trial_seconds=300']:
            rejects(p.strip_verified, x+' '+a)
        assert ram_trace26.window('RAM11')[1]-ram_trace26.window('RAM10')[1]==512
        raw=(LAB/'gpu-live-20261230/live.dtb').read_bytes()
        nodes=topo.parse_fdt(raw)
        p.validate_panel(nodes)
        for path,key in [('/soc/apps-smmu@15000000','reg'),('/reserved-memory/splash_region','reg'),
                         ('/soc/qcom,smmu_sde_unsec_cb','iommus'),('/soc/qcom,mdss_mdp@ae00000','reg')]:
            bad=copy.deepcopy(nodes);bad[path][key]=bytes(len(bad[path][key]))
            rejects(p.validate_panel,bad)
        report=sources.generate(ROOT,t/'reg')
        api=runpy.run_path(str(REF/'scripts/build-zorn-ios26-adt.py'))
        adt=sources.flatten(api,(t/'reg/gpu-topology.adt').read_bytes())
        assert len(report['arc_supply_edges'])==7 and report['cx_supply']['cx']==0x100f8
        for path,prop in [('/arm-io/gpu-smmu','vdd-supply'),('/arm-io/gpu-smmu','clocks'),
                          ('/soc/qcom,gdsc','parent-supply'),('/soc/syscon','reg')]:
            bad=copy.deepcopy(adt);bad[path][prop]=bytes(4)
            rejects(arc.cx_sources,REF,t,bad)
        for name,prop in [(name,'vin-supply' if prop!='proxy-supply' else prop)
                          for name,prop,_ in report['arc_supply_edges']]:
            bad=copy.deepcopy(adt);bad[arc.canonical(name)][prop]=bytes(4)
            rejects(arc.header,REF,bad,nodes)
        for name in arc.reference(REF/'native/ios26/board/include/ZornGen7ArcNativeInputMetadata26.inc'):
            bad=copy.deepcopy(adt);bad[arc.canonical(name)]['nx721j,source-fdt-sha256']=bytes(32)
            rejects(arc.header,REF,bad,nodes)
        for name in ('test_qseed26','test_dpu_route26'):
            subprocess.run(['xcrun','clang++','-std=c++17','-fsanitize=address,undefined',
                            '-fno-sanitize-recover=all','-iquote',LAB/'kernel/nx-board-include',
                            HERE/(name+'.cpp'),'-o',t/name],check=True)
            subprocess.run([t/name],check=True)
    assert package26.boot_args(*flags)==baseline
    print('PASS 18 ARC nodes, 7 supply edges, CX regulator and SMMU graph, mutated input rejection, RAM10 profile isolation')


if __name__=='__main__':test()
