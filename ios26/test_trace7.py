from pathlib import Path
import subprocess,sys,tempfile
from capture7 import headers,HERE,ABS
from read_trace26 import decode,load

def test(output):
    info=load(output/'boot/verified.json')
    identity=bytes.fromhex(info['trace']['trial_id'])
    names=load(output/'checks/staging.json')['bundles']
    with tempfile.TemporaryDirectory() as tmp:
        d=Path(tmp)
        headers(d)
        original=(HERE/'test_trace_store26.cpp').read_text()
        t=original.replace('122167040+writes && lba<122167552','122167552+writes && lba<122168064')
        t=t.replace('    nx6_emit(0xc0,0,0,0);','''    for(unsigned type:{4,9,14})nx6_emit(0x130,0,type,0);
    nx6_emit(0x131,0,(4ULL<<32)|1,620432);
    nx6_emit(0x132,0,(4ULL<<32)|1,65536);
    for(unsigned i=0;i<4899;i++)nx6_emit(0x123,5,1,0);
    nx6_emit(0x125,5,4899,1062);
    nx6_emit(0xc0,0,0,0);''')
        t=t.replace('nxFirst==5967','nxFirst==5990')
        (d/'test.cpp').write_text(t)
        exe=d/'test'
        subprocess.run(['xcrun','clang++','-std=c++17','-O1','-Wall','-Wextra','-Werror','-fsanitize=address,undefined',d/'test.cpp','-o',exe],check=True)
        for i in range(1,13):subprocess.run([exe,str(i),identity.hex()],check=True)
        data=subprocess.check_output([exe,'0',identity.hex()])
        r=decode(data,identity,names,'R7')
        assert r['status']=='closed' and not r['dropped'] and r['events'][0]['a']==ABS
        assert [e['codec'] for e in r['events'] if e['code']=='130']==[4,9,14]
        assert len([e for e in r['events'] if e['code']=='123'])==17
        assert len([e for e in r['events'] if e['code']=='124'])==5961
        assert r['events'][-1]['code']=='E2'
        assert not decode(data,identity,names,'R6')['events']
        assert not decode(data,b'0'*16,names,'R7')['events']
        damage=bytearray(data);damage[8195]^=2
        assert decode(damage,identity,names,'R7')['valid_frames']==2
        print('PASS R7 window, 131072 mutated packets, 12 faults, stale/cross-version/corrupted logs rejected')
        print('PASS synthetic 4899 failures aggregated to 17 samples, totals preserved, 5961 file receipts, terminal result preserved, no queue overflow')

if __name__=='__main__':test(Path(sys.argv[1]))
