"""NX721J native GPU bus translation, following K80 zorn_ios26_gpu_qtb_adt.py."""
import struct
from pathlib import Path

from capture26 import swap
from firmware26 import require
import gpu_topology26 as dt

PARENT='/arm-io/gpu-smmu'
NODE=PARENT+'/gpu-qtb'
SOURCE_PARENT=dt.SOURCES[PARENT]
SOURCE=SOURCE_PARENT+'/gpu_qtb@3de8000'


def project(native,linux):
    # The native controller itself remains a child of arm-io. Its only MMIO
    # child is resolved by XNU under the controller's own bus (not arm-io).
    parent=native[PARENT]
    node=native[NODE]
    source=linux[SOURCE]
    require(dt.children(linux,SOURCE_PARENT)==[SOURCE] and
            dt.children(native,PARENT)==[NODE],'QTB must be the only SMMU child')
    require(parent['compatible']==b'qcom,qsmmu-v500\0qcom,adreno-smmu\0' and
            parent['reg']==struct.pack('<QQ',0x2da0000,0x40000) and
            parent['#address-cells']==parent['#size-cells']==struct.pack('<I',1) and
            parent['ranges']==b'', 'Unqualified SMMU parent layout')
    physical,size=dt.cells(source['reg'])
    require((physical,size)==(0x3de8000,0x1000) and
            node['reg']==struct.pack('<QQ',physical-dt.ARM_BASE,size) and
            node['nx721j,source-path']==SOURCE.encode()+b'\0' and
            node['nx721j,source-fdt-sha256']==bytes.fromhex(dt.LIVE_SHA),
            'QTB range not from measured device')
    require(source['compatible']==node['compatible']==b'qcom,qsmmuv500-tbu\0qcom,qtb500\0'
            and dt.cells(source['qcom,stream-id-range'])==[0,1024]
            and dt.cells(source['qcom,iova-width'])==[49]
            and dt.cells(source['qcom,num-qtb-ports'])==[2]
            and not {'qcom,regulator-names','clock-names','qcom,active-only'}&source.keys(),
            'QTB capability mismatch')
    inter=dt.cells(source['interconnects'])
    require(len(inter)==4 and inter[1::2]==[0,512],'Unrecognized GPU TBU path')
    for index,provider in [(0,'/gem-noc'),(2,'/mc-virt')]:
        upstream=linux[dt.SOURCES[provider]]
        require(dt.cells(upstream['phandle'])==[inter[index]] and
                dt.cells(upstream['#interconnect-cells'])==[1] and
                native[provider]['phandle']==struct.pack('<I',dt.HANDLE_BASE+inter[index]),
                'Different interconnect provider '+provider)
    require(node['interconnects']==struct.pack('<4I',inter[0]+dt.HANDLE_BASE,0,inter[2]+dt.HANDLE_BASE,512),
            'Translated QTB interconnect link differs')
    # Explicit 2+1 cell counts give the same layout K80 gets from the XNU
    # defaults. With no ranges, the tuple is in absolute physical coordinates.
    parent['#address-cells']=struct.pack('<I',2)
    del parent['ranges']
    node['reg']=struct.pack('<III',physical,0,size)
    node['reg-names']=b'base\0'
    node['k80,source-icc-route']=struct.pack('>II',inter[1],inter[3])


def instrument(out):
    p=out/'NX721JGen7DarwinBoardOwner.cpp'
    code=swap(p.read_text(),'Zorn26RecordHostMmuFence(steps,raw);',
              'Zorn26RecordHostMmuFence(steps,raw);nx6_emit(0x1f2,int(raw),steps,0);')
    # The last entry is still published by the actual K80 CP image check.
    for label,var,n in [('CodeBind','code',69),('GxRegisters','configured',71),('GpuIrq','irq',73),
                        ('Cp','cp',75),('Zap','zap',77),('Bootstrap','complete',79),('Runtime','attached',81)]:
        anchor=f'Zorn26Record{label}Result({var});'
        code=swap(code,anchor,anchor+f'nx6_emit(0x1f3,int({var}),{n},0);')
    p.write_text(code)
    p=out/'NX721JGen7SmmuDomain26.cpp'
    code=swap(p.read_text(),'auto raw=state.haltHostQtb(board,power,budget);',
              'auto raw=state.haltHostQtb(board,power,budget);\n                            nx6_emit(0x1f4,int(raw),steps,state.host_gpu_qtb_result.held);')
    code=swap(code,'const auto preflight=s.observeHostMmuPreflight();',
              'const auto preflight=s.observeHostMmuPreflight();nx6_emit(0x1f5,0,preflight,boardResult);')
    p.write_text('extern "C" void nx6_emit(unsigned,int,unsigned long long,unsigned long long);\n'+code)
