"""Read-only full Recovery collection for RAM1, RAM2, RAM3, RAM4, RAM5, RAM6, RAM7, RAM8, RAM9, RAM10, RAM11 or RAM12. Decode separately after releasing USB."""
import argparse
import datetime
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import time
import zlib

from firmware26 import require, sha as file_sha
from read_trace26 import REGIONS

ROOT=Path(__file__).resolve().parents[3]
BLOCK=4096
DATA=15466496
PAGES=1048576


def main():
    require(__debug__, "Integrity checks require a non-optimized interpreter")
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--release',type=Path,required=True)
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--prior',type=Path,help='Optional verified prior capture for APFS clone reuse')
    opts=parser.parse_args()
    os.umask(0o077)
    source=opts.release.resolve(strict=True)
    prior=opts.prior.resolve(strict=True) if opts.prior else None
    OUT=opts.out.resolve()
    info=json.loads((source/'boot/verified.json').read_text())
    trial=info['trace']['trial_id']
    profile=info['ram_trace']['profile']
    require(profile in ('RAM1', 'RAM2', 'RAM3', 'RAM4', 'RAM5', 'RAM6', 'RAM7', 'RAM8', 'RAM9', 'RAM10', 'RAM11', 'RAM12', 'RAM13', 'RAM14', 'RAM15', 'RAM16', 'RAM17', 'RAM18', 'RAM19', 'RAM20', 'RAM21', 'RAM22', 'RAM23', 'RAM24', 'RAM25', 'RAM26', 'RAM27', 'RAM28', 'RAM29', 'RAM30', 'RAM31', 'RAM32') and (profile!='RAM1')==('k80_identity' in info) and (profile in ('RAM3', 'RAM4', 'RAM5', 'RAM6', 'RAM7', 'RAM8', 'RAM9', 'RAM10', 'RAM11', 'RAM12', 'RAM13', 'RAM14', 'RAM15', 'RAM16', 'RAM17', 'RAM18', 'RAM19', 'RAM20', 'RAM21', 'RAM22', 'RAM23', 'RAM24', 'RAM25', 'RAM26', 'RAM27', 'RAM28', 'RAM29', 'RAM30', 'RAM31', 'RAM32'))==('populated_cow' in info),'Unexpected trace profile')
    relative,absolute=REGIONS[profile]
    require(info['boot_sha256']==file_sha(source/'boot/boot.img') and
            info['ram_trace']['trial_id']==trial
            and (info['trace']['relative_lba'],info['trace']['absolute_lba'])==(relative,absolute)
            and 'nx721j-ram-log=1' in info['args'].split(), "Check the selected RAM package")
    require(not OUT.exists() and OUT.is_relative_to(ROOT/'.local-build/nx26'),"Fresh local capture directory required")
    devices=[l.split() for l in subprocess.check_output(['adb','devices'],text=True).splitlines()[1:] if l.strip()]
    require(len(devices)==1 and len(devices[0])==2 and devices[0][1]=='recovery', "Need one paired Recovery device")
    SERIAL=devices[0][0]
    OUT.mkdir(parents=True,exist_ok=False,mode=0o700)
    def sha(b): return hashlib.sha256(b).hexdigest()
    def js(name,value): (OUT/name).write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n')
    def shell(cmd,check=True):
     p=subprocess.run(['adb','-s',SERIAL,'shell','-T',cmd],stdin=subprocess.DEVNULL,capture_output=True,timeout=90)
     if check and p.returncode: raise RuntimeError((cmd,p.returncode,p.stderr.decode(errors='replace')))
     return p
    def raw(dev,first,n):
     b=shell(f'dd if={dev} bs=4096 skip={first} count={n} status=none').stdout
     assert len(b)==BLOCK*n,(first,n,len(b));return b
    def counts(): return list(map(int,shell('cat /sys/class/block/sda13/stat').stdout.split()))
    assert sha(SERIAL.encode())==(ROOT/'.local-build/nx721j-adb-id.sha256').read_text().strip()
    assert [x.split()[0] for x in subprocess.check_output(['adb','devices'],text=True).splitlines() if x.endswith('\trecovery')]==[SERIAL]
    assert shell('getprop ro.bootmode').stdout.strip()==b'recovery'
    assert shell('cat /sys/class/block/sda13/dev /sys/class/block/sda/queue/logical_block_size').stdout.split()==[b'8:13',b'4096']
    identity=shell('readlink -f /dev/block/by-name/unixnu; cat /sys/class/block/sda13/start /sys/class/block/sda13/size; ls -A /sys/class/block/sda13/holders; awk \'$3=="8:13"{print $3}\' /proc/self/mountinfo').stdout
    assert identity.decode().splitlines()==['/dev/block/sda13','857798656','134217728']
    (OUT/'partition-identity.txt').write_bytes(identity);before=counts();js('counters-before.json',before)
    for name,first,n,want in [('gpt-primary.bin',0,6,'39588e2b1ecc92acf9aef30c6ee29212e5578165e5d4bf20ad76c31f83ee6dfc'),('gpt-backup.bin',124002299,5,'51a1601a56deee12b81a921a52d4c8434e104215ecce372f63433bf622d0f02b')]:
     b=raw('/dev/block/sda',first,n);assert sha(b)==want,(name,sha(b));(OUT/name).write_bytes(b)
    meta=raw('/dev/block/sda13',DATA,33)
    assert meta[:4096]==(ROOT/'Z60U-output/NX721J-23G90-Data-host/data/shngdata-header.bin').read_bytes()
    (OUT/'data-metadata.bin').write_bytes(meta)
    trace=raw('/dev/block/sda13',relative,512)
    assert trace==raw('/dev/block/sda',absolute,512), 'RAM trace cross-device-view mismatch'
    (OUT/'trace.bin').write_bytes(trace)
    js('trace-receipt.json',dict(profile=profile,expected_trial_id=trial,relative_lba=relative,absolute_lba=absolute,sha256=sha(trace),double_read=True))

    retained=[]
    # The profile and its fixed physical extent are checked above. Derive
    # every earlier RAM window from its ordinal, never a second truncated list.
    labels=['R6','R7','R8','R9','R9B','R10']+['RAM'+str(i) for i in range(1,int(profile[3:]))]
    require(14942208+512*len(labels)==relative,'Historical window count mismatch')
    for ordinal,label in enumerate(labels):
     first=14942208+512*ordinal;value=raw('/dev/block/sda13',first,512)
     assert value==raw('/dev/block/sda13',first,512)
     name='trace-'+label+'.bin';(OUT/name).write_bytes(value)
     retained.append(dict(file=name,relative_lba=first,sha256=sha(value),double_read_verified=True))
    js('retained-traces.json',retained)
    (OUT/'misc-first-block.bin').write_bytes(raw('/dev/block/sda3',0,1))
    seedroot=ROOT/'Z60U-output/NX721J-23G90-Data-host/data'
    seedmanifest=json.loads((seedroot/'manifest.json').read_text())
    import runpy
    seedcopy=OUT/'Data-seed.hfsx'
    codec=runpy.run_path(str(ROOT/'references/UniXNU/drivers/DarwinBoot/Test/packed_ramdisk.py'))
    blob=(seedroot/'seed.dbrdisk').read_bytes()
    require(sha(blob)==seedmanifest['seed_sha256'],'Wrong packed seed')
    logical,pieces=codec['regions'](blob)
    require(logical==PAGES*BLOCK,'Unexpected seed size')
    with seedcopy.open('xb') as dest:
        dest.truncate(logical)
        for offset,chunk in pieces:
            dest.seek(offset)
            dest.write(chunk)
    h=hashlib.sha256()
    with seedcopy.open('rb') as f:
     while b:=f.read(16<<20):h.update(b)
    assert h.hexdigest()==seedmanifest['data_sha256']
    (OUT/'seed-manifest.json').write_text(json.dumps(seedmanifest,indent=2)+'\n')
    commands={'recovery.log':'cat /tmp/recovery.log','last_log':'cat /cache/recovery/last_log','dmesg.txt':'dmesg','last_kmsg.txt':'cat /proc/last_kmsg','cmdline.txt':'cat /proc/cmdline','bootconfig.txt':'cat /proc/bootconfig','properties.txt':'getprop','mountinfo.txt':'cat /proc/self/mountinfo','partitions.txt':'cat /proc/partitions','block-links.txt':'ls -l /dev/block/by-name','pstore-list.txt':'ls -la /sys/fs/pstore','fdt.bin':'cat /sys/firmware/fdt','recovery-log-list.txt':'find /tmp /cache/recovery /metadata/recovery /data/misc/recovery -maxdepth 4 -type f 2>/dev/null; true'}
    commands.update({'logcat.txt':'logcat -b all -d -v threadtime','boot-reason.txt':'getprop ro.boot.bootreason; getprop sys.boot.reason; cat /proc/uptime','kernel-log-list.txt':'ls -l /sys/kernel/debug/*boot* /sys/kernel/debug/*last*kmsg* /proc/last_kmsg /sys/fs/pstore /cache/recovery /metadata/recovery /data/misc/recovery 2>&1; true'})
    availability={}
    for name,cmd in commands.items():
     p=shell(cmd,False);(OUT/name).write_bytes(p.stdout);availability[name]={'returncode':p.returncode,'bytes':len(p.stdout),'stderr':p.stderr.decode(errors='replace')}
    for directory,prefix in [('/sys/fs/pstore','pstore'),('/cache/recovery','cache-recovery'),('/metadata/recovery','metadata-recovery'),('/data/misc/recovery','data-misc-recovery')]:
     p=shell('find '+directory+' -maxdepth 4 -type f 2>/dev/null',False)
     for path in p.stdout.decode().splitlines():
      if not path.startswith(directory+'/') or any(c not in 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789/_-.,' for c in path):continue
      r=shell('cat '+path,False);name=prefix+'-'+path[len(directory)+1:].replace('/','_');(OUT/name).write_bytes(r.stdout);availability[name]={'returncode':r.returncode,'bytes':len(r.stdout)}
    bitmap=meta[4096:];runs=[];present=0
    for i,v in enumerate(bitmap):
     if not v:continue
     for j in range(8):
      if not v&(1<<j):continue
      page=i*8+j;present+=1
      if runs and sum(runs[-1])==page and runs[-1][1]<2048:runs[-1][1]+=1
      else:runs.append([page,1])
    print('Data pages',present,'extents',len(runs),'raw bytes',present*BLOCK,flush=True)
    baseline=prior
    old_index={}
    if baseline:
        assert json.loads((baseline/'acquisition.json').read_text())['complete']
        old_index={(r['page'],r['pages']):r for r in json.loads((baseline/'extent-index.json').read_text())}
        subprocess.run(['cp','-c',str(baseline/'Data-overlay.zlib'),str(OUT/'Data-overlay.zlib')],check=True)
    else:
        (OUT/'Data-overlay.zlib').touch(exist_ok=False)
    records=[];started=time.monotonic();reused=0;added=0
    def digests(items):
     cmd='\n'.join('dd if=/dev/block/sda13 bs=4096 skip=%d count=%d status=none | sha256sum'%(DATA+33+p,n) for p,n in items)
     res=[x.split()[0] for x in shell(cmd).stdout.decode().splitlines()]
     assert len(res)==len(items)
     return res
    with (OUT/'Data-overlay.zlib').open('r+b') as f:
     for i in range(0,len(runs),16):
      items=runs[i:i+16]
      for (p,n),digest in zip(items,digests(items),strict=True):
       prior=old_index.get((p,n))
       if prior and prior['sha256']==digest:
        records.append(prior);reused+=1
       else:
        b=raw('/dev/block/sda13',DATA+33+p,n)
        assert sha(b)==digest
        encoded=zlib.compress(b,3)
        assert shutil.disk_usage(OUT).free>len(encoded)+(36<<20)
        f.seek(0,2);pos=f.tell();f.write(encoded);added+=len(encoded)
        records.append(dict(page=p,pages=n,sha256=digest,encoded_offset=pos,encoded_bytes=len(encoded)))
      print('first pass',len(records),len(runs),'same',reused,'new bytes',added,flush=True)
     f.flush();os.fsync(f.fileno())
    js('local-storage.json',dict(mode='APFS clone' if baseline else 'fresh verified capture',baseline_source=str(baseline) if baseline else None,reused_streams=reused,appended_bytes=added))
    js('extent-index.json',records)
    assert sum(r['pages'] for r in records)==present==sum(x.bit_count() for x in bitmap)
    with (OUT/'Data-overlay.zlib').open('rb') as f:
     for k in range(0,len(records),16):
      batch=records[k:k+16]
      cmd='\n'.join('dd if=/dev/block/sda13 bs=4096 skip=%d count=%d status=none | sha256sum'%(DATA+33+r['page'],r['pages']) for r in batch)
      hashes=[x.split()[0] for x in shell(cmd).stdout.decode().splitlines()]
      assert hashes==[r['sha256'] for r in batch],k
      for rec in batch:
       f.seek(rec['encoded_offset']);b=zlib.decompress(f.read(rec['encoded_bytes']))
       assert len(b)==rec['pages']*BLOCK and sha(b)==rec['sha256']
      print('verified',k+len(batch),'/',len(records),'elapsed',int(time.monotonic()-started),flush=True)
    assert meta==raw('/dev/block/sda13',DATA,33),'metadata changed'
    assert trace==raw('/dev/block/sda13',relative,512),'trace changed'
    after=counts();js('counters-after.json',after)
    assert after[4:8]==before[4:8] and after[11:15]==before[11:15],('writes or discard changed',before,after)
    for name,cmd in [('dmesg-end.txt','dmesg'),('recovery-end.log','cat /tmp/recovery.log')]:
     p=shell(cmd,False);(OUT/name).write_bytes(p.stdout)
    for t in retained:
     assert sha(raw('/dev/block/sda13',t['relative_lba'],512))==t['sha256']
    assert shell('getprop ro.bootmode').stdout.strip()==b'recovery'
    assert all(availability[x]['bytes']>0 for x in ['recovery.log','dmesg.txt','properties.txt','fdt.bin'])
    p=shell('logcat -b all -d -v threadtime',False)
    (OUT/'logcat-end.txt').write_bytes(p.stdout)
    assert shell('getprop ro.bootmode').stdout.strip()==b'recovery'
    endcounts=counts()
    assert endcounts[4:8]==before[4:8] and endcounts[11:15]==before[11:15]
    js('counters-final.json',endcounts)
    js('availability.json',availability)
    manifest=[]
    for path in sorted(OUT.iterdir()):
     if not path.is_file():continue
     h=hashlib.sha256()
     with path.open('rb') as f:
      while b:=f.read(16<<20):h.update(b)
     manifest.append({'file':path.name,'bytes':path.stat().st_size,'sha256':h.hexdigest()})
    js('files.json',manifest)
    js('acquisition.json',dict(time=datetime.datetime.now().astimezone().isoformat(),complete=True,scope=profile+' startup trace; volatile iOS Data unavailable after reboot. iOS26 sda13 retained trace and pre-existing persistent Data; readable Recovery logs, kernel logs and pstore',logical_data_bytes=4<<30,present_pages=present,extents=len(records),overlay_bytes=(OUT/'Data-overlay.zlib').stat().st_size,seed_verified=True,metadata_stable=True,trace_stable=True,extents_verified_twice=True,local_decompression_verified=True,read_only=True,write_and_discard_counters_unchanged=True,phone_released=True,before=before,after=after,unavailable=[k for k,v in availability.items() if v['returncode']]))
    print('CAPTURE COMPLETE; PHONE RELEASED',str(OUT),flush=True)


if __name__=='__main__':main()
