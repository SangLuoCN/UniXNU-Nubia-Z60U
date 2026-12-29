from pathlib import Path
import subprocess,sys,tempfile
from capture9 import headers,HERE,ABS
from read_trace26 import decode,load

def test(output):
    info=load(output/'boot/verified.json')
    identity=bytes.fromhex(info['trace']['trial_id'])
    names=load(output/'checks/staging.json')['bundles']
    with tempfile.TemporaryDirectory() as tmp:
        d=Path(tmp)
        headers(d)
        subprocess.run(['xcrun','clang++','-std=c++17','-O1','-Wall','-Wextra','-Werror','-fsanitize=address,undefined',HERE/'test_terminal9.cpp','-o',d/'terminal'],check=True)
        subprocess.run([d/'terminal'],check=True)
        print('PASS time limits, counter and deadline boundaries, passive service matching, repeated requests and display')
        original=(HERE/'test_trace_store26.cpp').read_text()
        t=original.replace('122167040+writes && lba<122167552','122168576+writes && lba<122169088')
        t=t.replace('    nx6_emit(0xc0,0,0,0);','''    for(unsigned type:{4,9,14})nx6_emit(0x130,0,type,0);
    nx6_emit(0x131,0,(4ULL<<32)|1,620432);
    nx6_emit(0x132,0,(4ULL<<32)|1,65536);
    for(unsigned i=0;i<4899;i++)nx6_emit(0x123,5,1,0);
    nx6_emit(0x125,5,4899,1062);
    nx6_emit(0x150,0,1,1);
    nx6_emit(0x151,0,8,9);
    nx6_emit(0xc0,0,0,0);''')
        t=t.replace('nxFirst==5967','nxFirst==5992')
        (d/'test.cpp').write_text(t)
        exe=d/'test'
        subprocess.run(['xcrun','clang++','-std=c++17','-O1','-Wall','-Wextra','-Werror','-fsanitize=address,undefined',d/'test.cpp','-o',exe],check=True)
        for i in range(1,13):subprocess.run([exe,str(i),identity.hex()],check=True)
        data=subprocess.check_output([exe,'0',identity.hex()])
        r=decode(data,identity,names,'R9')
        assert r['status']=='closed' and not r['dropped'] and r['events'][0]['a']==ABS
        assert [e['codec'] for e in r['events'] if e['code']=='130']==[4,9,14]
        assert len([e for e in r['events'] if e['code']=='123'])==17
        assert len([e for e in r['events'] if e['code']=='124'])==5961
        assert r['events'][-1]['code']=='E2'
        assert [e['service_flags'] for e in r['events'] if e['code'] in ('150','151')]==[['registration'],['registration','single_missing']]
        for rev in ('R6','R7','R8'):
            assert not decode(data,identity,names,rev)['events']
        assert not decode(data,b'0'*16,names,'R9')['events']
        damage=bytearray(data);damage[8195]^=2
        assert decode(damage,identity,names,'R9')['valid_frames']==2
        print('PASS R9 window, 131072 mutated packets, 12 faults, stale/cross-version/corrupted logs rejected')
        print('PASS synthetic 4899 failures aggregated to 17 samples, totals preserved, 5961 file receipts, terminal result preserved, no queue overflow')

if __name__=='__main__':test(Path(sys.argv[1]))
