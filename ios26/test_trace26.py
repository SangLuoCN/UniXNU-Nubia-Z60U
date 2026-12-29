"""Offline tests for the R6 writer and decoder. Uses synthetic events only."""
import subprocess,sys,struct,zlib,tempfile
from pathlib import Path
from read_trace26 import decode,load

def tests(release):
    tag=bytes.fromhex(load(release/'boot/verified.json')['trace']['trial_id'])
    bundles=load(release/'checks/staging.json')['bundles']
    with tempfile.TemporaryDirectory() as tmp:
        exe=Path(tmp)/'test'
        subprocess.run(['xcrun','clang++','-std=c++17','-O1','-Wall','-Wextra','-Werror',
                        '-fsanitize=address,undefined',Path(__file__).with_name('test_trace_store26.cpp'),'-o',exe],check=True)
        for i in range(1,13):subprocess.run([exe,str(i),tag.hex()],check=True)
        raw=subprocess.check_output([exe,'0',tag.hex()])
    print('PASS simulated store, 131072 mutated packets, stale/occupied block, GPT, read/write/scsi/compare/timeout gates, duplicate start')
    def check(data,expected,run=tag):
        r=decode(data,run,bundles)
        assert r['status']==expected,(r['status'],expected)
        return r
    r=check(raw,'closed')
    assert len(r['events'])==5967 and r['events'][-1]['code']=='E2' and r['events'][-1]['result']==22
    assert len({e['app'] for e in r['events'] if 'app' in e})==50
    print('PASS synthetic capture, 5961 files in 50 apps, E2 01 16 decoded, pages',r['valid_frames'])
    check(bytes(len(raw)),'empty')
    check(raw,'foreign',bytes(x^1 for x in tag))
    for pos in (0,24,73,4018,4064,4093,8196):
        tmp=bytearray(raw);tmp[pos]^=4
        assert check(tmp,'damaged')['valid_frames']==pos//4096
    tmp=bytearray(raw);tmp[8192:]=bytes(len(tmp)-8192)
    assert check(tmp,'incomplete')['valid_frames']==2
    for pos in (24,28,32,36,56,4064,4072):
        tmp=bytearray(raw);tmp[pos]^=1
        struct.pack_into('<I',tmp,4092,zlib.crc32(tmp[:4092]))
        assert not check(tmp,'invalid')['valid_frames']
    tmp=bytearray(raw);tmp[-1]=1
    check(tmp,'trailing-records')
    print('PASS truncated suffix, bad checksum, foreign ID, nonempty tail, wrong LBA/count/sequence, commit marker and chain validation')
if __name__=='__main__':tests(Path(sys.argv[1]))
