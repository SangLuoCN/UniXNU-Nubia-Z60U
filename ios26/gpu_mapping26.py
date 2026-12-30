"""Match native register names to their retained ranges, never by position in the full Linux table."""
import struct
from pathlib import Path
from firmware26 import require
from media_dt26 import WINDOWS
from capture26 import swap
HERE=Path(__file__).resolve().parent
FILES=('gpu_mapping26.py','NX721JMapping14.inc','NX721JEPSS14.inc')


def project_apertures(device,source,retained,base):
    expected=WINDOWS[device]
    raw_names=source['reg-names']
    require(raw_names.endswith(b'\0'),'Unterminated Linux register names')
    names=raw_names[:-1].decode('ascii').split('\0')
    # The incoming native projection still contains all Linux windows,
    # already translated into the arm-io bus as little-endian 64-bit pairs.
    raw=source['reg']
    require(all(names) and len(names)==len(set(names)) and len(raw)==16*len(names),
            'Malformed Linux register list')
    actual=dict(zip(names,struct.iter_unpack('<QQ',raw)))
    encoded=bytearray()
    for name,(physical,size) in expected.items():
        require(name in actual and actual[name]==(physical-base,size),
                'Register resource moved '+name)
        encoded.extend(struct.pack('<QQ',*actual[name]))
    selected=b''.join(name.encode()+b'\0' for name in expected)
    require(retained['reg']==encoded and retained['reg-names']==selected,
            'Unqualified original resource order '+device)
    return selected


def check_topology(nodes):
    from gpu_topology26 import cells
    driver=nodes['/soc/qcom,cpufreq-hw']
    handle,=cells(driver['phandle'])
    cpus=sorted((p,d) for p,d in nodes.items() if p.startswith('/cpus/cpu@') and p.count('/')==2)
    require(len(cpus)==8 and [cells(c['qcom,freq-domain']) for _,c in cpus]==
            [[handle,i] for i in (0,0,3,3,3,1,1,2)],'EPSS domain membership changed')


def monitor(text):
    text=swap(text,'static void nxMonitor12(void *, wait_result_t)',
              (HERE/'NX721JEPSS14.inc').read_text()+'\nstatic void nxMonitor12(void *, wait_result_t)')
    text=swap(text,'    for(unsigned seq=1;;++seq){','''    unsigned nextWarning=700;
    bool cpuCapped=false;
    for(unsigned seq=1;;++seq){''')
    text=swap(text,'        if(complete) {','''        if(complete && !cpuCapped) {
            if(!nx14LimitCpu()){
                __atomic_store_n(&nxTemperature12,2u,__ATOMIC_RELEASE);
                break;
            }
            cpuCapped=true;
        }
        if(complete) {''')
    text=swap(text,'        if(seq==1 || !(seq%80))nx6_emit(0x1e3,0,sample.pack(seq),armed);',
              '''        const int peak=sample.cpu.hottest>sample.gpu.hottest?sample.cpu.hottest:sample.gpu.hottest;
        const bool warning=peak>=int(nextWarning);
        if(warning)nextWarning=(unsigned(peak)/10+1)*10;
        if(warning || seq==1 || !(seq%20))nx6_emit(0x1e3,0,sample.pack(seq),armed);''')
    return text


def record(out):
    p=out/'NX721JGen7StartupOwner26.cpp'
    body=swap(p.read_text(),'static void nx11Domains(', (HERE/'NX721JMapping14.inc').read_text()+'\nstatic void nx11Domains(')
    body=swap(body,'    if(s.commandDbCapturedResources)nx11Domains(&s.result);',
              '    if(s.commandDbCapturedResources){nx14Mapping(s.maps);nx11Domains(&s.result);}')
    p.write_text(body)
