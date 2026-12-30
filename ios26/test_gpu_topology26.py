"""Validate the measured projection and malformed-source failure boundaries."""
from pathlib import Path
import copy,hashlib,runpy,struct,subprocess
import gpu_topology26 as g
BASE=Path(__file__).resolve().parents[3]

def rejects(fn,*args):
    try:fn(*args)
    except (ValueError,UnicodeError,struct.error,KeyError):return
    raise AssertionError('Invalid GPU source accepted')

def main():
    fdt=BASE/'.local-build/nx26/gpu-live-20261230/live.dtb';raw=fdt.read_bytes();source=g.parse_fdt(raw)
    assert hashlib.sha256(raw).hexdigest()==g.LIVE_SHA
    # Independent libfdt-backed reader checks the parser's exact source bytes.
    for path,key in [(g.GPU,'qcom,chipid'),(g.GMU,'reg'),('/soc/clock-controller@100000','clocks'),
                     ('/firmware/qcom_scm','compatible')]:
        words=subprocess.check_output(['fdtget','-t','bx',fdt,path,key],text=True).split()
        assert source[path][key]==bytes(int(x,16) for x in words)
    for broken in [raw[:39],raw[:-1],b'BAD!'+raw[4:]]:rejects(g.parse_fdt,broken)
    bad=bytearray(raw);struct.pack_into('>I',bad,8,len(raw)+4);rejects(g.parse_fdt,bytes(bad))
    baseline=(BASE/'.local-build/nx26/bound-root/kernel.macho.adt').read_bytes()
    projected,report=g.project(BASE,fdt,baseline)
    api=runpy.run_path(str(BASE/'references/UniXNU-zorn/scripts/build-zorn-ios26-adt.py'))
    tree,end=api['parse_adt'](projected);assert end==len(projected)
    def props(path):return dict(api['find_node'](tree,path)[0])
    old,_=api['parse_adt'](baseline)
    for path in ['/','/chosen','/chosen/memory-map','/arm-io/ufshc','/arm-io/apps-smmu','/cpus']:
        assert props(path)==dict(api['find_node'](old,path)[0]),path
    assert props('/firmware/qcom_scm')['compatible']==source['/firmware/qcom_scm']['compatible']
    assert props('/gcc')['phandle']==struct.pack('<I',g.HANDLE_BASE+0x2e)
    assert props('/arm-io/gpucc')['phandle']==struct.pack('<I',g.HANDLE_BASE+0x4d)
    assert props('/nx721j-gpu-providers/p41')['AAPL,phandle']==struct.pack('<I',g.HANDLE_BASE+0x41)
    for path in ('/arm-io/gpu-smmu','/nx721j-gpu-providers/p41','/soc/rsc'):
        assert props(path)['interrupt-parent']==struct.pack('<I',1),path
    assert props('/arm-io/gpu')['reg']==dict(api['find_node'](old,'/arm-io/gpu')[0])['reg']
    assert props('/gpu-bus-source')['interconnects']==source[g.GPU]['interconnects']
    assert report['references']>=70 and not report['gpu_activation']
    assert report['consumer_source_tables_rebuilt'] is False
    # Missing providers, duplicate handles and dangling references fail.
    bad=copy.deepcopy(source);bad['/soc/clock-controller@100000']['phandle']=source['/soc/clock-controller@3d90000']['phandle']
    rejects(g.Projection,bad,g.LIVE_SHA)
    bad=copy.deepcopy(source);bad[g.GPU]['clocks']=struct.pack('>II',0xeeee,0)
    rejects(lambda:g.Projection(bad,g.LIVE_SHA).build())
    bad=copy.deepcopy(source);bad[g.GPU]['clocks']=struct.pack('>I',0x2e)
    rejects(lambda:g.Projection(bad,g.LIVE_SHA).build())
    bad=copy.deepcopy(source);bad['/firmware/qcom_scm']['compatible']=b'qcom,scm\0'
    rejects(g.Projection,bad,g.LIVE_SHA)
    p=g.Projection(source,g.LIVE_SHA);p.build()
    for dest,path in p.mapping.items():
        if path.startswith('/soc/rsc@17a00000/'):
            assert dest.startswith('/soc/rsc/'),(dest,path)
    print('PASS live FDT vs libfdt, strict parser, native handles/clock edges, RSC ancestry, BE source tables, unchanged UFS/GIC/root')
if __name__=='__main__':main()
