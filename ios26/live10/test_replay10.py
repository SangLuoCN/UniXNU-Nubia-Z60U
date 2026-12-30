"""Exercise Recovery collection on saved files, never issue an ADB command."""
import io,contextlib,subprocess,tempfile,os,json,re,sys,hashlib,zlib,struct
from unittest.mock import patch
from pathlib import Path
base=Path.cwd()
src=base/'references/Z60U-26.6.2/ios26';sys.path.insert(0,str(src))
import collect_ram_trace26 as collect
import capture10,ram_trace26 as ram,test_trace10,test_ram_trace26
release=Path(sys.argv[1]).resolve()
v=json.loads((release/'boot/verified.json').read_text())
profile=v['ram_trace']['profile']
assert profile in ('RAM10', 'RAM11', 'RAM12', 'RAM13', 'RAM14', 'RAM15', 'RAM16', 'RAM17', 'RAM18', 'RAM19', 'RAM20', 'RAM21', 'RAM22', 'RAM23', 'RAM24', 'RAM25', 'RAM26', 'RAM27', 'RAM28', 'RAM29', 'RAM30', 'RAM31', 'RAM32')
prior='RAM'+str(int(profile[3:])-1)
rel,absolute=ram.window(profile)
page=b'X'*4096
ranges={(0,1):hashlib.sha256(page).hexdigest()}
with tempfile.TemporaryDirectory(dir=base/'.local-build/nx26') as t:
    d=Path(t);headers=d/'test';headers.mkdir()
    capture10.headers(headers);ram.headers(headers,profile)
    (headers/'test.cpp').write_text(test_ram_trace26.harness(profile))
    test_trace10.compile_test(headers/'test.cpp',headers/'test')
    raw=subprocess.check_output([headers/'test','0',v['trace']['trial_id']])
    out=d/'case'; synthetic=d/'mock';synthetic.mkdir()
    (synthetic/'.local-build/nx26').mkdir(parents=True)
    (synthetic/'.local-build/nx721j-adb-id.sha256').write_text(hashlib.sha256(b'mocked').hexdigest())
    (synthetic/'Z60U-output').symlink_to(base/'Z60U-output')
    (synthetic/'references').symlink_to(base/'references')
    old=d/'fixtures';old.mkdir()
    (old/'trace.bin').write_bytes(bytes([0x5a])*2097152)
    for n in ('primary','backup'):(old/('gpt-'+n+'.bin')).write_bytes((base/'.local-build/nx26/arm-recovery-23g90-r10'/(n+'-live.bin')).read_bytes())
    (old/'misc-first-block.bin').write_bytes(bytes(4096))
    header=(base/'Z60U-output/NX721J-23G90-Data-host/data/shngdata-header.bin').read_bytes()
    (old/'data-metadata.bin').write_bytes(header+bytes([1])+bytes(32*4096-1))
    (old/'partition-identity.txt').write_text('/dev/block/sda13\n857798656\n134217728\n')
    collect.ROOT=synthetic;out=synthetic/'.local-build/nx26/result'
    reads=[]
    def mock(args,**kwargs):
        assert args[:5]==['adb','-s','mocked','shell','-T']
        cmd=args[-1]
        if cmd.startswith('dd '):
            reply=b''
            for ln in cmd.splitlines():
                dev,start,count=re.match(r'dd if=(\S+) bs=4096 skip=(\d+) count=(\d+)',ln).groups()
                first=int(start);n=int(count)
                if 'sha256sum' in ln:
                    reply+=(ranges[first-15466496-33,n]+'  -\n').encode();continue
                if first in (rel,absolute):
                    reads.append((dev,first,n));reply=raw;continue
                files={0:'gpt-primary.bin' if n==6 else 'misc-first-block.bin',124002299:'gpt-backup.bin',15466496:'data-metadata.bin'}
                if 14942208<=first<rel:reply=(old/'trace.bin').read_bytes();continue
                if first==15466496+33:reply=page;continue
                reply=(old/files[first]).read_bytes()
        elif cmd=='getprop ro.bootmode':reply=b'recovery\n'
        elif cmd.startswith('readlink -f'):reply=(old/'partition-identity.txt').read_bytes()
        elif cmd.startswith('cat /sys/class/block/sda13/dev'):reply=b'8:13\n4096\n'
        elif cmd=='cat /sys/class/block/sda13/stat':reply=b'0 '*17
        else:
            assert cmd.startswith(('cat ','getprop','find ','ls ','dmesg','logcat '))
            reply=b'mock\n'
        return subprocess.CompletedProcess(args,0,reply,b'')
    def devices(args,**kwargs):
        assert args==['adb','devices'];return 'List of devices attached\nmocked\trecovery\n'
    realrun=subprocess.run
    def io_run(args,**kwargs):
        if args[0]=='cp':return realrun(args,**kwargs)
        return mock(args,**kwargs)
    with patch.object(sys,'argv',['collect','--out',str(out),'--release',str(release)]),patch.object(subprocess,'run',io_run),patch.object(subprocess,'check_output',devices),contextlib.redirect_stdout(io.StringIO()):
        collect.main()
    assert reads==[('/dev/block/sda13',rel,512),('/dev/block/sda',absolute,512),('/dev/block/sda13',rel,512)]
    assert (out/'trace.bin').read_bytes()==raw and (out/('trace-'+prior+'.bin')).read_bytes()==(old/'trace.bin').read_bytes()
    assert json.loads((out/'acquisition.json').read_text())['complete']
    for label,blob,expected in [('closed',raw,0),('incomplete',raw[:4*4096]+bytes(len(raw)-4*4096),2),('damaged',(old/'trace.bin').read_bytes(),2)]:
        f=d/(label+'.bin');f.write_bytes(blob)
        r=subprocess.run([sys.executable,'-B',src/'read_trace26.py','--input',f,'--release',release,'--revision',profile,'--out',d/label],capture_output=True)
        assert r.returncode==expected,r.stderr
        result=json.loads((d/label/'summary.json').read_text())
        assert result['status']==label and (d/label/'timeline.md').exists()
        print('PASS',label,result['valid_frames'],'frames',result['events'],'events')
    print('PASS host-only mocked collection, two views and late recheck; previous trace preserved; no device access')
