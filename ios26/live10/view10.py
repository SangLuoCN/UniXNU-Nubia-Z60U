#!/usr/bin/env python3
"""View the RAM10 CDC recording over the paired V3 service or decode offline."""
import argparse,base64,hashlib,json,os,sys,time,subprocess
from pathlib import Path
from livewire import Decoder,Display,MAX,check
import target10 as target

def follow(out,fetch,verbose=False,once=False):
    out.mkdir(exist_ok=True,parents=True)
    raw=out/'cdc.raw'
    if raw.is_symlink():raise ValueError('unexpected symlink')
    decoder=Decoder(target.TRIAL);display=Display()
    digest=hashlib.sha256()
    status=None
    import fcntl
    with raw.open('a+b') as stream:
        fcntl.flock(stream,fcntl.LOCK_EX|fcntl.LOCK_NB)
        check(stream.tell()<=MAX,'oversized local log')
        stream.seek(0);prefix=stream.read()
        digest.update(prefix)
        with (out/'frames.jsonl').open('w',encoding='utf-8') as index:
            def accept(body,show):
                for frame in decoder.feed(body):
                    index.write(json.dumps(frame,separators=(',',':'))+'\n')
                    for line in display.render(frame,verbose):
                        if show:print(line,flush=True)
                index.flush()
            accept(prefix,False)
            if prefix:print('已加载本地记录',decoder.frames,'帧',decoder.events,'条事件',flush=True)
            failed=0
            while True:
                offset=stream.tell()
                try:r=fetch(offset)
                except (OSError,subprocess.TimeoutExpired,RuntimeError) as exc:
                    failed+=1
                    if once or failed>=30:raise
                    if failed in (1,10,20):print('日志只读连接中断，等待恢复',str(exc)[:130],flush=True)
                    time.sleep(2);continue
                failed=0
                check(r['trial']==target.TRIAL and r['sha256']==target.BOOT and r['offset']==offset,'wrong trial or offset')
                chunk=base64.b64decode(r['data'],validate=True)
                check(0<=offset<=offset+len(chunk)<=r['size']<=MAX and len(chunk)<=32768,'invalid reply dimensions')
                state=r['state']
                if (state,r.get('note'))!=status:
                    print(time.strftime('%H:%M:%S'),state,r.get('note',''),flush=True)
                    status=(state,r.get('note'))
                if chunk:
                    stream.write(chunk);stream.flush();digest.update(chunk)
                    accept(chunk,True)
                if stream.tell()!=r['size']:
                    check(bool(chunk),'zero-length nonterminal reply')
                    continue
                check(digest.hexdigest()==r['raw_sha256'],'Windows / Mac raw hash differs')
                summary=dict(trial=target.TRIAL,boot_sha256=target.BOOT,state=state,bytes=stream.tell(),
                             frames=decoder.frames-(decoder.start_frame or 0),events=decoder.events-(decoder.start_event or 0),
                             first_frame=decoder.start_frame,missing_events=decoder.start_event,skipped=decoder.skipped,sha256=digest.hexdigest(),
                             lost=decoder.lost,ufs_lost=decoder.retained,closed=decoder.closed)
                (out/'summary.json').write_text(json.dumps(summary,indent=2)+'\n')
                if state in ('closed','loss','archived','incomplete','error','timeout','cancelled'):
                    os.fsync(stream.fileno())
                    print(json.dumps(summary,ensure_ascii=False))
                    decoder.finish()
                    return
                if once:return
                time.sleep(1)

def replay(path,verbose=False):
    decoder=Decoder(target.TRIAL);display=Display()
    with path.open('rb') as f:
        while data:=f.read(4096):
            for frame in decoder.feed(data):
                for line in display.render(frame,verbose):print(line)
    print(decoder.frames,'帧',decoder.events,'条事件，丢失',decoder.lost)
    decoder.finish()

def main():
    os.umask(0o077)
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--replay',type=Path)
    parser.add_argument('--all',action='store_true')
    parser.add_argument('--once',action='store_true')
    parser.add_argument('--out',type=Path)
    parser.add_argument('--bridge',type=Path)
    args=parser.parse_args()
    if args.replay:return replay(args.replay,args.all)
    here=Path(__file__).resolve()
    root=next((d for d in here.parents if (d/'.local-build/nx-lan/v3/windows.pub').is_file()),None)
    if not args.bridge and root is None:parser.error('指定已配对的 --bridge 目录')
    folder=(args.bridge or root/'.local-build/nx-lan/v3').resolve()
    dest=args.out or folder.parents[1]/'nx26/live-captures'/target.TRIAL
    import connect_live10 as conn
    pin=(folder/'windows.pub').read_text().strip()
    conn.IDENTITY=folder.parent/'mac_key'
    def fetch(offset):
        try:return conn.request(pin,'logs',sha=target.BOOT,offset=offset)
        except conn.Refused as exc:raise RuntimeError('检查 Windows 是否已运行 RAM10 版 START.cmd。'+str(exc)) from exc
    print('仅接收 RAM10 日志，Ctrl+C 只停止查看。文件保存在',dest,flush=True)
    return follow(dest,fetch,args.all,args.once)

if __name__=='__main__':
    try:main()
    except KeyboardInterrupt:print('已停止查看，Windows 继续采集。')
    except (OSError,RuntimeError,ValueError,KeyError,subprocess.TimeoutExpired) as exc:
        sys.exit('日志未完整确认，原始记录保留。'+str(exc))
