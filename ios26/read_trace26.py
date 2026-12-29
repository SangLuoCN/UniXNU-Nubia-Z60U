"""Read an R6, R7, R8, R9 or R10 log after Recovery, or decode a saved 2 MiB snapshot offline. No device writes."""
import argparse
import collections
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import re
import struct
import subprocess
import time
import zlib

BLOCK, COUNT, REL, ABS = 4096, 512, 14942208, 122167040
REGIONS={'R6':(REL,ABS),'R7':(14942720,122167552),'R8':(14943232,122168064),'R9':(14943744,122168576),
         'R10':(14944768,122169600)}
HEADER=struct.Struct('<8s16s6I2Q')
EVENT=struct.Struct('<QIiQQ')
TAIL=struct.Struct('<8sIIQII')
CODES={
    0x100:'根卷已验证，日志启动',0x101:'请求发布 Data 媒体',0x102:'加载 PID 1',0x105:'PID 1 映像加载返回',
    0x103:'PID 1 调用计数',0x104:'PID 1 系统调用非零返回',0x106:'PID 1 请求 spawn',0x107:'spawn 返回',
    0x108:'PID 1 系统调用',0x109:'PID 1 调用返回',
    0x110:'原始应用来源核验',0x111:'原始应用目录缺失',0x112:'检测到应用准备标记',
    0x113:'选择应用',0x114:'处理子项失败',0x115:'应用目录遍历结果',0x116:'应用暂存错误',
    0x117:'应用提交阶段结束',0x118:'应用准备返回',0x119:'会话目录检查返回',
    0x11a:'会话目录属性',0x120:'服务请求激活',0x121:'服务激活返回',0x122:'文件操作失败',
    0x123:'打开源文件失败',0x125:'系统应用失败合计',
    0x130:'压缩读取器注册',0x131:'压缩文件校验',0x132:'压缩文件读取',
    0x160:'IOKitBSDInit 返回值快照',0x161:'应用迁移分支',0x162:'应用暂存标记查询',
    0x150:'缓存加载器服务观测点',0x151:'AMFI 服务匹配观测',
    0x140:'检查 Data 根目录属主',0x141:'更改前属性',0x142:'XNU 更改属主返回',
    0x143:'同步目录及卷返回',0x144:'重新读取目录属性',0x145:'属主处理结果',
    0xe4:'Data 根目录属主修复未通过',
    0x124:'应用文件复制完成',0xc0:'PID 1 首个 BSD 调用',0xc1:'mount 入口',0xc2:'mount 返回',
    0xc3:'fork 入口',0xc4:'fork 返回',0xc5:'wait4 入口',0xc6:'execve 入口',
    0xd0:'请求执行 launchd.ios',0xd1:'系统应用准备入口',0xd2:'应用暂存目录',0xd3:'清理暂存内容',
    0xd4:'应用复制进度',0xd5:'应用遍历返回',0xd6:'会话目录检查入口',
    0xd7:'音频准备',0xd8:'Wi-Fi 准备',0xd9:'Metal 准备',0xda:'基带准备',
    0xdb:'继续加载 launchd',0xdc:'launchd 激活函数返回成功',0xdd:'激活后 PID 1 发出 BSD 调用',
    0xe1:'系统应用准备失败',0xe2:'会话目录检查失败',0xe3:'launchd 激活失败',
}
SERVICES={1:'usermanagerd',2:'SpringBoard',3:'backboardd',4:'launchd_cache_loader',5:'watchdogd',6:'installd',7:'lsd'}
CALLS={1:'exit',2:'fork',7:'wait4',59:'execve',167:'mount',244:'posix_spawn'}


def require(cond,why):
    if not cond:raise ValueError(why)


def digest(raw):return hashlib.sha256(raw).hexdigest()


def load(path):return json.loads(path.read_bytes())


def now():return dt.datetime.now().astimezone().isoformat(timespec='seconds')


def save(path,obj):
    with path.open('x') as f:json.dump(obj,f,ensure_ascii=False,indent=2);f.write('\n')


def decode(raw,run_id,bundles,revision='R6'):
    _,absolute=REGIONS[revision]
    require(len(raw)==BLOCK*COUNT and len(run_id)==16,'snapshot geometry')
    out=[];frames=[];prev=0;status='limit';last_time=0;dropped=0
    for slot in range(COUNT):
        p=raw[BLOCK*slot:BLOCK*(slot+1)]
        if not any(p):
            status='incomplete' if slot else 'empty'
            break
        magic,tag,index,n,first,prior,loss,flags,t,lba=HEADER.unpack_from(p)
        done,si,ni,total,pad,crc=TAIL.unpack_from(p,4064)
        if zlib.crc32(p[:4092])!=crc:
            status='damaged';break
        if tag!=run_id:status='foreign';break
        if not (magic==b'NX6LOG01' and done==b'NX6DONE1' and index==slot and n<=125 and
                first==len(out) and prior==prev and (si^index)==(ni^n)==0xffffffff and
                total==first+n<=8192 and not pad and not (flags&~3) and lba==absolute+slot and
                loss>=dropped and last_time<=t<=300000000 and not any(p[64+n*32:4064])):
            status='invalid';break
        batch=[]
        for i in range(n):
            us,op,err,a,b=EVENT.unpack_from(p,64+32*i)
            if revision!='R10' and (op in (0x160,0x161,0x162) or (op in (0x120,0x121) and a>4)):
                status='invalid';break
            if revision not in ('R9','R10') and op in (0x150,0x151):
                status='invalid';break
            if revision!='R8' and (op==0xe4 or 0x140<=op<=0x145):
                status='invalid';break
            if op not in CODES or us>300000000 or (revision=='R6' and op in (0x123,0x125,0x130,0x131,0x132)):
                status='invalid';break
            e=dict(sequence=first+i,us=us,code=f'{op:X}',stage=CODES[op],result=err,a=a,b=b)
            if op in (0x150,0x151):
                e['service_flags']=[k for mask,k in ((1,'registration'),(2,'list_request'),(4,'single_found'),(8,'single_missing')) if b&mask]
            if op in (0x141,0x144):e.update(uid=a>>32,gid=a&0xffffffff,mode=oct(b&0o7777))
            if op==0x145:e['owner_step']=a
            if op==0x130:e['codec']=a
            if op in (0x131,0x132):e.update(codec=a>>32,occurrence=a&0xffffffff)
            if op in (0x113,0x123,0x124):mask=a
            elif op in (0x114,0x116):mask=a
            elif op==0x111 and a<len(bundles):mask=1<<a
            else:mask=0
            if mask and not mask&(mask-1) and mask.bit_length()<=len(bundles):
                e['app']=bundles[mask.bit_length()-1]
            if op in (0x110,0x115):e['missing']=[name for j,name in enumerate(bundles) if not a&(1<<j)]
            if op==0x11a:e.update(uid=a>>32,gid=a&0xffffffff,index=b>>32,mode=oct(b&0xffff))
            if op==0x160:e['operation']='not observed' if a==0xffffffff else f'IOKitBSDInit={a}'
            if op==0x161:e['operation']='migration active' if a else 'migration inactive'
            if op==0x162:e['operation']={0:'marker found',2:'marker absent'}.get(a,f'lookup errno={a}')
            if op in (0x120,0x121):e['service']=SERVICES.get(a,'unknown')
            if op in (0x108,0x109,0x104):e['syscall']=CALLS.get(a,str(a))
            if op==0x122:e['operation']={1:'open',2:'read',3:'write',4:'fsync'}.get(a,'unknown')
            batch.append(e)
        if len(batch)!=n:break
        if not slot and (not batch or batch[0]['code']!='100' or batch[0]['a']!=absolute or batch[0]['b']!=COUNT):
            status='missing-start';break
        out+=batch
        prev=crc;last_time=t;dropped=loss
        frames.append(dict(page=slot,events=n,us=t,loss=loss,flags=flags))
        if flags:status='limit' if flags&2 else 'closed';break
    if status in ('closed','empty','incomplete') and any(raw[len(frames)*BLOCK:]):
        status='trailing-records'
    return dict(revision=revision,trial_id=run_id.hex(),sha256=digest(raw),status=status,valid_frames=len(frames),
                last_us=last_time,dropped=dropped,frames=frames,events=out)


def analyze(result,dest):
    events=result['events'];codes={e['code'] for e in events}
    errors=[e for e in events if e['code'] in ('E1','E2','E3','E4')]
    copies=collections.Counter(e.get('app','unknown') for e in events if e['code']=='124')
    summary={k:v for k,v in result.items() if k not in ('events','frames')}
    summary.update(events=len(events),first_terminal_error=errors[0] if errors else None,
                   pid1='C0' in codes,launchd_requested='D0' in codes,
                   activated='DC' in codes,pid1_after_activation='DD' in codes,
                   copied_files=sum(copies.values()),files_by_bundle=copies,
                   first_errors=[e for e in events if e['result'] and e['code'] not in ('104','109')][:12])
    if result['revision'] in ('R7','R8','R9','R10'):
        summary.update(registrations={str(e['codec']):e['result'] for e in events if e['code']=='130'},
                       source_open_error_samples=[e for e in events if e['code']=='123'][:10],
                       staging_totals=[e for e in events if e['code']=='125'],
                       codec_failures=[e for e in events if e['code'] in ('131','132') and e['result']][:12])
    if result['revision']=='R10':
        summary['startup_checkpoints']=[e for e in events if e['code'] in ('160','161','162')]
        summary['service_activation']=[e for e in events if e['code'] in ('120','121')]
    if result['revision'] in ('R9','R10'):
        summary['service_observations']=[e for e in events if e['code'] in ('150','151')]
        summary['session_passed']=any(e['code']=='119' and e['a']==13 and not e['result'] for e in events)
    if result['revision']=='R8':
        changes=[e for e in events if e['code'] in ('140','141','142','143','144','145')]
        summary['owner_events']=changes
        summary['owner_rechecked']=any(e['code']=='144' and not e['result'] and
                                       e['uid']==e['gid']==0 and e['mode']=='0o755' for e in changes)
        summary['owner_noop']=any(e['code']=='145' and e['owner_step']==4 and not e['result'] for e in changes)
        summary['session_passed']=any(e['code']=='119' and e['a']==13 and not e['result'] for e in events)
    save(dest/'decoded.json',result);save(dest/'summary.json',summary)
    lines=['# '+result['revision']+' 启动记录','',f"有效日志页 {result['valid_frames']}，状态 {result['status']}，丢弃事件 {result['dropped']}。"]
    if not events:lines+=['没有可归属于本轮的有效记录。']
    elif errors:
        e=errors[0];lines+=[f"首个终止阶段为 {e['code']} {e['stage']}，返回 {e['result']}，附加值 {e['a']}。"]
    lines+=['','| 试运行秒数 | 阶段 | 返回值 | 附加数据 |','|---:|---|---:|---|']
    for e in events:
        if e['code'] in ('124','104','106','107','108','109') and not e['result']:continue
        detail=', '.join(str(e[k]) for k in ('app','operation','service','syscall') if k in e)
        if 'service_flags' in e:detail=' / '.join(e['service_flags'])
        if 'uid' in e:detail=f"UID {e['uid']} GID {e['gid']} mode {e['mode']}"
        if 'codec' in e:detail='type '+str(e['codec'])+' × '+str(e.get('occurrence',1))
        lines.append(f"| {e['us']/1e6:.6f} | {e['code']} {e['stage']} | {e['result']} | {detail} {e['a']} / {e['b']} |")
    (dest/'timeline.md').write_text('\n'.join(lines)+'\n')
    return summary


def collect(base,seconds,revision='R6'):
    relative,absolute=REGIONS[revision]
    adb=Path.home()/'Library/Android/sdk/platform-tools/adb'
    pin=(base/'.local-build/nx721j-adb-id.sha256').read_text().strip()
    deadline=time.monotonic()+seconds
    def devices():
        return [l.split()[:2] for l in subprocess.check_output([adb,'devices'],text=True,timeout=8).splitlines()[1:] if l.strip()]
    while True:
        rows=devices()
        if rows:
            require(len(rows)==1 and digest(rows[0][0].encode())==pin,'unpaired or ambiguous device')
            if rows[0][1]=='recovery':break
        require(time.monotonic()<deadline,'paired Recovery unavailable')
        time.sleep(2)
    serial=rows[0][0]
    def read(cmd):
        p=subprocess.run([adb,'-s',serial,'shell','-T',cmd],stdin=subprocess.DEVNULL,
                         capture_output=True,timeout=35)
        require(p.returncode==0,'Recovery read failed')
        return p.stdout
    def check():
        require(devices()==[[serial,'recovery']],'changed transport')
        require(read('getprop ro.serialno').strip()==serial.encode(),'wrong serial')
        v=read("""getprop ro.bootmode;getprop ro.twrp.version;id -u;readlink -f /dev/block/by-name/unixnu
cat /sys/class/block/sda13/dev /sys/class/block/sda13/start /sys/class/block/sda13/size /sys/class/block/sda/queue/logical_block_size
ls -A /sys/class/block/sda13/holders
awk '$3=="8:13"{print $3}' /proc/self/mountinfo""").decode().splitlines()
        require(v==['recovery','3.7.1_12-Color597-V1.0','0','/dev/block/sda13','8:13','857798656','134217728','4096'],'Recovery geometry/usage')
        pins=load(base/'Z60U-output/NX721J-iOS26.6.2/geometry/device-geometry.json')['snapshot_sha256']
        h=[digest(read(f'dd if=/dev/block/sda bs=4096 skip={a} count={n} status=none')) for a,n in [(0,6),(124002299,5)]]
        require(h==pins,'GPT changed')
        return [int(x) for x in read('cat /sys/class/block/sda13/stat').split()]
    first=check()
    p=read(f'dd if=/dev/block/sda13 bs=4096 skip={relative} count=512 status=none')
    q=read(f'dd if=/dev/block/sda bs=4096 skip={absolute} count=512 status=none')
    last=check()
    require(len(p)==BLOCK*COUNT and p==q and all(first[i]==last[i] for i in (4,6,11,13)),
            'different reads or changed write/discard counters')
    return p,dict(read_at=now(),gpt_checked=True,double_read=True,no_write_delta=True)


def main():
    os.umask(0o077)
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--workspace',type=Path,default=Path(__file__).resolve().parents[3])
    parser.add_argument('--input',type=Path,help='Decode local raw file without ADB')
    parser.add_argument('--wait',type=int,default=0,help='Seconds to wait for the paired TWRP')
    parser.add_argument('--out',type=Path)
    parser.add_argument('--revision',choices=list(REGIONS),default='R6')
    a=parser.parse_args()
    relative,absolute=REGIONS[a.revision]
    base=a.workspace.resolve()
    release=base/f'Z60U-output/NX721J-23G90-{a.revision}'
    rec=load(release/'boot/verified.json')
    trace=rec['trace']
    require(rec['trial_revision']==a.revision and rec['boot_sha256']==digest((release/'boot/boot.img').read_bytes()),'image identity')
    require((trace['relative_lba'],trace['absolute_lba'],trace['block_size'],trace['block_count'])==(relative,absolute,BLOCK,COUNT),'log region')
    bundles=load(release/'checks/staging.json')['bundles']
    require(len(set(bundles))==len(bundles)==50 and all(re.fullmatch(r'[\w .+-]+\.app',n) for n in bundles),'bundle list')
    raw,note=(a.input.read_bytes(),dict(source='offline')) if a.input else collect(base,a.wait,a.revision)
    result=decode(raw,bytes.fromhex(trace['trial_id']),bundles,a.revision)
    out=a.out or base/'Z60U-output'/(f'NX721J-23G90-{a.revision}-log-'+trace['trial_id'])
    out.mkdir(mode=0o700,parents=True,exist_ok=False)
    (out/'trace.bin').write_bytes(raw)
    save(out/'receipt.json',dict(**note,boot_sha256=rec['boot_sha256'],sha256=digest(raw)))
    summary=analyze(result,out)
    print(out,json.dumps({k:v for k,v in summary.items() if k not in ('files_by_bundle','first_errors')},ensure_ascii=False))
    if not result['events'] or result['status']!='closed' or result['dropped']:raise SystemExit(2)

if __name__=='__main__':main()
