"""Real V3 loopback; fake Fastboot and USB enumerate/read. No phone or remote host."""
import base64,contextlib,hashlib,io,json,logging,socket,sys,tempfile,threading,zlib
from pathlib import Path
from types import SimpleNamespace
root=Path(__file__).resolve().parents[4]
win,first,second=map(lambda s:Path(s).resolve(),sys.argv[1:])
sys.path[:0]=[str(win),str(second/'Mac-Live'),str(root/'.local-build/nx-lan/v3')]
import auto_cdc,bridge,collector10,connect,connect_live10,livewire,nximage
from cdc_identity import Identity
connect_live10.IDENTITY=connect.IDENTITY
logging.getLogger('paramiko').setLevel(logging.CRITICAL)
def fail(f,*a,**kw):
    try:f(*a,**kw)
    except (nximage.Refused,connect_live10.Refused,ValueError):return
    raise AssertionError(f)
def wire(t):
    def packet(i):
        h=livewire.HEADER.pack(b'NXLIVE05',bytes.fromhex(t),i,0,0,0,123+i,2-i,0,0,0)
        return h[:-4]+zlib.crc32(h).to_bytes(4,'little')
    return packet(0)+packet(1)
def port(serial):
    return SimpleNamespace(vid=0x1209,pid=1,serial_number=serial,device='COM17')
tid='1f'*16
mark=b'\0NX721J RAM102 CDC\0NX102'+tid.upper().encode()+b'\0'+bytes.fromhex(tid)
for cut in range(len(mark)+1):
    ident=Identity(nximage.require,tid)
    ident.update(mark[:cut]);ident.update(mark[cut:])
    assert ident.result()['cdc_trial']==tid
def bad(data):
    ident=Identity(nximage.require,tid)
    ident.update(data);ident.result()
for blob in (mark+mark,mark[:-1],mark.replace(b'NX102',b'NX103'),mark.replace(b'1F',b'1D'),mark[:30]):
    fail(bad,blob)
fail(collector10.choose,[port('X'),port('X')],'X')
assert collector10.choose([port('Y')],'X') is None
print('PASS split markers, mismatched revision, trial, binary, duplicate and wrong serial')
with tempfile.TemporaryDirectory() as tmp:
    state=Path(tmp)
    sent=threading.Event()
    calls=[]
    session=bridge.Session(tmp,'NEVER_RUN','simulated',True,tmp)
    def recorder(path,binding):
        return collector10.Recorder(path,binding,
            lambda: [port('unrelated'),port(binding.serial)] if sent.is_set() else [],
            lambda name:io.BytesIO(wire(binding.TRIAL)))
    session.live=auto_cdc.Captures(tmp,recorder)
    def fake(*args,**kw):
        if args==('devices',):return 'simulated\tfastboot'
        assert args[:2]==('-s','simulated')
        if args[2]=='getvar':return args[3]+': '+{'product':'pineapple','unlocked':'yes','is-userspace':'no'}[args[3]]
        assert args[2]=='boot' and session.live.current.ready.is_set() and not sent.is_set()
        calls.append(session.live.current.target.BOOT);sent.set()
        return 'SIMULATED'
    session.fastboot=fake
    host=bridge.host_key()
    line='NX721J-V3 127.0.0.1 22222 ssh-ed25519 '+host.get_base64()
    def action(cmd,**kw):return connect.request(line,cmd,loopback=True,**kw)
    def fetch(sha):return connect_live10.request(line,'logs',sha=sha,offset=0,loopback=True)
    stop=threading.Event()
    archives={}
    with socket.socket() as server,contextlib.redirect_stdout(io.StringIO()):
        server.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
        server.bind(('127.0.0.1',22222));server.listen(3)
        thread=threading.Thread(target=bridge.listen,args=(server,host,bridge.client_key(),session,lambda:not stop.is_set(),True),daemon=True)
        thread.start()
        try:
            assert action('status')['cdc_auto']
            for folder in [first,second]:
                sent.clear()
                path=folder/'boot/boot.img'
                meta=json.loads((folder/'boot/verified.json').read_text())
                sha,trial=meta['boot_sha256'],meta['trace']['trial_id']
                assert action('upload',path=path)['cdc_trial']==trial
                assert action('status')['staged_cdc_trial']==trial
                fail(action,'boot',sha=sha)
                assert not sent.is_set()
                assert action('verify',sha=sha)['cdc_trial']==trial
                assert action('boot',sha=sha)['attempted']
                r=session.live.current
                r.runner.join(4)
                assert r.status=='closed',r.note
                assert action('status')['cdc_trial']==trial
                fail(action,'boot',sha=sha)
                archives[sha]=wire(trial)
                for h,data in archives.items():
                    assert base64.b64decode(fetch(h)['data'])==data
            assert calls==list(archives) and session.count==2
            for h,data in archives.items():
                assert base64.b64decode(auto_cdc.Captures(tmp).fetch(h,0)['data'])==data
            fail(fetch,'0'*64)
        finally:
            stop.set();thread.join(3)
print('PASS two distinct boot.img files in one running V3 bridge, preboot COM readiness, no repeat, current and archived reads, restart recovery')
