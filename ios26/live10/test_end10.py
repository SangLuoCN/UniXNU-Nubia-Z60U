"""Offline build/stream tests. The only socket is a loopback SSH listener. No physical device."""
from pathlib import Path
import threading,sys,json,hashlib,io,logging,subprocess,tempfile,socket,os,contextlib
from types import SimpleNamespace
root=Path(__file__).resolve().parents[4]
src=Path(__file__).resolve().parent
out,work,win=map(lambda a:Path(a).resolve(),sys.argv[1:])
v=root/'.local-build/nx-lan/v3'
sys.path[:0]=[str(win),str(out/'Mac-Live'),str(v)]
import auto_cdc,connect,bridge,collector10,connect_live10,livewire,target10,view10
from nximage import Refused
connect_live10.IDENTITY=connect.IDENTITY
logging.getLogger('paramiko').setLevel(logging.CRITICAL)
sha=target10.BOOT
trial=target10.TRIAL
profile=json.loads((out/'checks/ram-trace.json').read_text())['profile']
assert profile in ('RAM10', 'RAM11', 'RAM12', 'RAM13', 'RAM14', 'RAM15', 'RAM16', 'RAM17', 'RAM18', 'RAM19', 'RAM20', 'RAM21', 'RAM22', 'RAM23', 'RAM24', 'RAM25', 'RAM26', 'RAM27', 'RAM28', 'RAM29', 'RAM30', 'RAM31', 'RAM32')
sys.path.insert(0,str(src.parent))
import test_ram_trace26,test_trace10,read_trace26
with tempfile.TemporaryDirectory() as code:
    code=Path(code)
    import shutil
    shutil.copytree(out/'source/emitted',code,dirs_exist_ok=True)
    (code/'ram.cpp').write_text(test_ram_trace26.harness(profile))
    test_trace10.compile_test(code/'ram.cpp',code/'ram')
    raw=subprocess.check_output([code/'ram','0',trial])
    d=read_trace26.decode(raw,bytes.fromhex(trial),json.loads((out/'checks/staging.json').read_text())['bundles'],profile)
    assert d['status']=='closed' and not d['dropped']
events=b''.join(raw[i*4096+64:i*4096+64+32*f['events']] for i,f in enumerate(d['frames']))
def refuse(fun,*a,**kw):
    try:fun(*a,**kw)
    except (Refused,ValueError,connect_live10.Refused):return
    raise AssertionError('did not reject')
def port(serial):return SimpleNamespace(vid=0x1209,pid=1,serial_number=serial,device='COM21')
identity='NX'+profile[3:]+trial.upper()
good=port(identity)
assert collector10.choose([port(None),port('wrong')],identity) is None
assert collector10.choose([port(None),good],identity)=='COM21'
refuse(collector10.choose,[good,good],identity)
with tempfile.TemporaryDirectory() as tmp:
    tmp=Path(tmp)
    subprocess.run(['xcrun','clang++','-std=c++17','-fsanitize=address,undefined','-fno-sanitize-recover=all',
                    '-iquote',out/'source/emitted','-iquote',work/'progress/usb5',src/'test_transport.cpp','-o',tmp/'tx'],check=True)
    wire=subprocess.check_output([tmp/'tx',trial],input=events)
    def decode(data,step):
        dec=livewire.Decoder(trial)
        frames=[f for i in range(0,len(data),step) for f in dec.feed(data[i:i+step])]
        dec.finish()
        return b''.join(livewire.EVENT.pack(e['us'],int(e['code'],16),e['result'],e['a'],e['b']) for f in frames for e in f['events'])
    for n in (1,63,64,512,4096,len(wire)):assert decode(wire,n)==events
    for invalid in (wire[:8]+bytes(16)+wire[24:],wire[:-1],wire+b'extra',wire[:64]+wire[3136:],wire[:105]+bytes([wire[105]^1])+wire[106:]):
        refuse(decode,invalid,63)
    print('PASS typed binary C++ to Python, exact '+profile+' simulated event bytes, 30-minute simulated ring, busy+short completion, overflow, bad CRC, truncation, trial ID, sequence')
    class FakeSerial(io.BytesIO):
        def read(self,n):return super().read(min(n,63))
    started=threading.Event()
    calls=[]
    def fake(*args,**kw):
        if args==('devices',):return 'simulated\tfastboot'
        assert args[:2]==('-s','simulated')
        if args[2]=='getvar':return args[3]+': '+{'product':'pineapple','unlocked':'yes','is-userspace':'no'}[args[3]]
        assert args[2]=='boot' and session.live.current.ready.is_set() and not calls
        calls.append(1);started.set()
        return 'SIMULATED'
    def wait_ports():return [good] if started.is_set() else []
    session=bridge.Session(tmp,'NEVER_RUN','simulated',True,tmp)
    session.live=auto_cdc.Captures(tmp,lambda path,binding:collector10.Recorder(path,binding,wait_ports,lambda port:FakeSerial(wire)))
    session.fastboot=fake
    host=bridge.host_key()
    line='NX721J-V3 127.0.0.1 22222 ssh-ed25519 '+host.get_base64()
    def action(cmd,**kw):return connect.request(line,cmd,loopback=True,**kw)
    def fetch(offset):return connect_live10.request(line,'logs',sha=sha,offset=offset,loopback=True)
    stop=threading.Event()
    with socket.socket() as server, contextlib.redirect_stdout(io.StringIO()):
        server.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
        server.bind(('127.0.0.1',22222));server.listen(3)
        thread=threading.Thread(target=bridge.listen,args=(server,host,bridge.client_key(),session,lambda:not stop.is_set(),True),daemon=True)
        thread.start()
        try:
            assert action('status')['cdc_auto'] and session.live.current is None
            refuse(fetch,0)
            refuse(connect_live10.request,line,'logs',sha='0'*64,offset=0,loopback=True)
            assert action('upload',path=out/'boot/boot.img')['sha256']==sha
            refuse(action,'boot',sha=sha)
            assert not calls and session.live.current is None
            assert action('verify',sha=sha)['sha256']==sha
            assert action('boot',sha=sha)['attempted']
            session.live.current.runner.join(5)
            assert session.live.current.status=='closed',session.live.current.note
            assert action('status')['boots_this_run']==1 and len(calls)==1
            refuse(action,'boot',sha=sha)
            dest=tmp/'mac'
            dest.mkdir()
            (dest/'cdc.raw').write_bytes(wire[:130])
            view10.follow(dest,fetch,once=True)
            assert (dest/'cdc.raw').read_bytes()==wire==session.live.current.raw.read_bytes()
            assert json.loads((dest/'summary.json').read_text())['events']==len(events)//32
            assert auto_cdc.Captures(tmp).fetch(sha,0)['state']=='archived'
            refuse(fetch,len(wire)+1)
            refuse(session.live.fetch,sha,-1)
        finally:stop.set();thread.join(3)
    print('PASS localhost V3 SSH, real '+profile+' package upload and verify, mocked boot and COM, preboot listener, offset replay, no automatic retry')
    print('bytes',len(wire),'events',len(events)//32,'stream SHA256',hashlib.sha256(wire).hexdigest())
