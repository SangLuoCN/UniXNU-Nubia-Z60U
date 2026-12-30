"""Replay the ARM64 QTB lookup on both boot images and test malformed input refusals."""
from pathlib import Path
import struct,sys,os,copy
import gpu_qtb26 as qt
import gpu_topology26 as topo
from test_k80_identity26 import BASE,REF,LAB,read_image,check_interrupts


def check(folder):
    os.environ['PATH']=str(BASE/'.local-build/mtools-4.0.49')+os.pathsep+os.environ['PATH']
    def nodes(p):
        return check_interrupts.nodes(read_image(p)[0]['kernel.macho.adt'],REF)
    def entries(n):
        p=n[qt.PARENT]
        a,b=[int.from_bytes(p[k],'little') for k in ('#address-cells','#size-cells')]
        assert a in (1,2) and b==1
        reg=n[qt.NODE]['reg'];size=4*(a+b)
        assert len(reg)%size==0
        return [(int.from_bytes(reg[i:i+4*a],'little'),int.from_bytes(reg[i+4*a:i+size],'little')) for i in range(0,len(reg),size)]
    old,new=nodes(BASE/'RAM14-测试包'),nodes(folder)
    assert entries(old)==[(0x2de8000,0),(0x1000,0)] and 'k80,source-icc-route' not in old[qt.NODE]
    assert entries(new)==[(0x3de8000,0x1000)] and 'ranges' not in new[qt.PARENT]
    assert struct.unpack('>II',new[qt.NODE]['k80,source-icc-route'])==(0,512)
    live=topo.parse_fdt((LAB/'gpu-live-20261230/live.dtb').read_bytes())
    def patch(n,source):qt.project(n,source)
    for path,key in [(qt.SOURCE,'interconnects'),(qt.SOURCE,'reg'),(qt.SOURCE,'qcom,stream-id-range'),
                     (qt.SOURCE,'qcom,num-qtb-ports'),(topo.SOURCES['/gem-noc'],'phandle')]:
        bad=dict(live);bad[path]=dict(live[path]);bad[path][key]=bytes(len(bad[path][key]))
        try:patch(copy.deepcopy(old),bad)
        except ValueError:continue
        raise AssertionError('bad Linux input accepted')
    for path,key in [(qt.NODE,'reg'),(qt.NODE,'interconnects'),(qt.NODE,'nx721j,source-fdt-sha256'),(qt.PARENT,'#size-cells')]:
        bad=copy.deepcopy(old);bad[path][key]=bytes(len(bad[path][key]))
        try:patch(bad,live)
        except ValueError:continue
        raise AssertionError('bad native input accepted')
    patch(old,live)
    assert old[qt.NODE]==new[qt.NODE] and old[qt.PARENT]==new[qt.PARENT]
    print('PASS RAM14 2 zero-length entries -> 1 native QTB descriptor, 0x3de8000 / 4096, NoC 0 -> 512, 9 malformed cases rejected')


if __name__=='__main__':check(Path(sys.argv[1]))
