from pathlib import Path
import sys,subprocess,tempfile
from capture8 import headers,HERE,ABS
from read_trace26 import decode,load,analyze

def test(output):
    info=load(output/'boot/verified.json')
    tag=bytes.fromhex(info['trace']['trial_id'])
    apps=load(output/'checks/staging.json')['bundles']
    with tempfile.TemporaryDirectory() as tmp:
        d=Path(tmp)
        headers(d)
        code=(HERE/'test_trace_store26.cpp').read_text()
        code=code.replace('122167040+writes && lba<122167552','122168064+writes && lba<122168576')
        code=code.replace('nx6_emit(0xe2,22,1,0);','''nx6_emit(0x140,0,0,0);
    nx6_emit(0x141,0,(501ULL<<32)|20,040755);nx6_emit(0x142,0,0,0);
    nx6_emit(0x143,0,7,0);nx6_emit(0x144,0,0,040755);nx6_emit(0x145,0,9,0);
    nx6_emit(0x119,0,13,0);nx6_emit(0xdc,0,0,0);nx6_emit(0xdd,0,0,0);''')
        code=code.replace('nxFirst==5967','nxFirst==5975')
        (d/'test.cpp').write_text(code)
        exe=d/'test'
        subprocess.run(['xcrun','clang++','-std=c++17','-O1','-Wall','-Wextra','-Werror','-fsanitize=address,undefined',d/'test.cpp','-o',exe],check=True)
        for i in range(1,13):subprocess.run([exe,str(i),tag.hex()],check=True)
        raw=subprocess.check_output([exe,'0',tag.hex()])
        r=decode(raw,tag,apps,'R8')
        assert r['status']=='closed' and not r['dropped'] and r['events'][0]['a']==ABS
        summary=analyze(r,d)
        assert summary['owner_rechecked'] and summary['session_passed'] and not summary['owner_noop']
        assert summary['owner_events'][1]['uid']==501 and summary['owner_events'][1]['gid']==20
        assert summary['copied_files']==5961 and summary['activated'] and summary['pid1_after_activation']
        assert not decode(raw,tag,apps,'R7')['events'] and not decode(raw,b'0'*16,apps,'R8')['events']
        raw=bytearray(raw);raw[8195]^=2
        assert decode(raw,tag,apps,'R8')['valid_frames']==2
        print('PASS R8 synthetic owner change/readback, original session checks, 131072 packet mutations and 12 injected faults')
        print('PASS R7 and wrong ID refused, truncated chain detected, 5961 synthetic file receipts and launchd events')

if __name__=='__main__':test(Path(sys.argv[1]))
