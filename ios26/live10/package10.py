"""Generate offline Windows V3 extension and matching Mac client for one audited RAM10 image."""
from pathlib import Path
import sys,shutil,json,hashlib,zipfile
HOME=Path(__file__).resolve().parent
BASE=HOME.parents[3]
OLD=BASE/'.local-build/nx-lan/v3'
ORIG=OLD/'extracted/NX721J-LAN-V3'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def swap(s,a,b):
    if s.count(a)!=1:raise ValueError('V3 source drift '+a)
    return s.replace(a,b)
def mac_client():
    # Private variant of the pinned V3 client accepts only the read-only command.
    s=(OLD/'connect.py').read_text().split('def main():')[0]
    s=swap(s,'from nximage import check, require, Refused',"""class Refused(Exception):pass
def require(ok,reason):
    if not ok:raise Refused(reason)""")
    s=swap(s,'sha=None, path=None, loopback=False','sha=None, offset=0, loopback=False')
    a=s.index('    command = action')
    b=s.index('    with tempfile.TemporaryDirectory()',a)
    s=s[:a]+'''    require(action=='logs' and re.fullmatch('[0-9a-f]{64}',sha or '') and
            type(offset) is int and 0<=offset<=5683200,'Invalid log request')
    command=f'logs {sha} {offset}'
'''+s[b:]
    s=swap(s,"with (path if action=='upload' else Path('/dev/null')).open","with Path('/dev/null').open")
    s=swap(s,"timeout=210 if action=='upload' else 135","timeout=12")
    return s[:s.index("    if action!='status'")]+"""    require(reply.get('sha256')==sha and reply.get('offset')==offset,'Log response mismatch')
    return reply
"""

def windows():
    s=(ORIG/'bridge.py').read_text()
    s=swap(s,'import profile_store','import profile_store,collector10,target10')
    s=swap(s,"(?:status|upload ","(?:logs [0-9a-f]{64} (?:0|[1-9][0-9]{0,6})|status|upload ")
    s=swap(s,"        self.used = Path(state)","        self.live=collector10.Recorder(state)\n        self.used = Path(state)")
    s=swap(s,"        if action == 'status':","""        if action=='logs':
            return self.live.fetch(tokens[0],int(tokens[1]))
        if action == 'status':""")
    s=swap(s,'info = dict(protocol=3, armed=self.armed,','info = dict(protocol=3, cdc_version=10, cdc_trial=target10.TRIAL, cdc_boot=target10.BOOT, cdc_state=self.live.status, armed=self.armed,')
    s=swap(s,'                self.mark_used(sha)',"""                if sha==target10.BOOT:
                    self.live.start()
                    try:
                        require(self.device()==phone, 'Phone changed while starting capture')
                        require(channel.get_transport().is_active() and not channel.closed, 'Disconnected before boot')
                        require(time.monotonic()<self.expires,'Staging expired')
                        self.mark_used(sha)
                    except Exception:
                        self.live.cancel.set()
                        raise
                else:
                    self.mark_used(sha)""")
    s=swap(s,'        print(msg,flush=True)',"        if action!='logs':print(msg,flush=True)")
    s=swap(s,"print('NX721J LAN V3 | foreground", "print('NX721J LAN V3 + RAM10 CDC | foreground")
    # Do not silently reset the previous pairing or consumed-image history.
    s=swap(s,'    change=cfg is None or',"""    require(cfg is not None,'Existing paired V3 Windows profile required. Use the original Windows account.')
    change=cfg is None or""")
    return s
def build(out,wheel,staging):
    info=json.loads((out/'boot/verified.json').read_text())
    rec=info['ram_trace']
    assert rec['profile'] in ('RAM10','RAM11') and info['boot_sha256']==sha(out/'boot/boot.img')
    tid=rec['trial_id']
    assert len(bytes.fromhex(tid))==16
    profile=rec['profile']
    version=profile[3:]
    def render(text):
        return text.replace('RAM10',profile).replace('NX10','NX'+version).replace('cdc_version=10','cdc_version='+version)
    if profile=='RAM11':
        receipt=json.loads((out/'checks/graphics.json').read_bytes())
        assert (receipt['trial_id'],receipt['boot_sha256'],receipt['profile'])==(tid,info['boot_sha256'],profile)
    w=staging/('NX721J-LAN-V3-'+profile)
    m=out/'Mac-Live'
    w.mkdir(exist_ok=True,parents=True);m.mkdir(exist_ok=True)
    for f in ('START.cmd','SETUP.cmd','profile_store.py','nximage.py','mac_key.pub'):
        shutil.copyfile(ORIG/f,w/f)
    for row in (ORIG/'SHA256SUMS.txt').read_text().splitlines():
        h,n=row.split('  ',1)
        assert sha(ORIG/n)==h,n
    shutil.copytree(ORIG/'wheels',w/'wheels',dirs_exist_ok=True)
    assert sha(wheel)=='c4451db6ba391ca6ca299fb3ec7bae67a5c55dde170964c7a14ceefec02f2cf0'
    shutil.copyfile(wheel,w/'wheels'/wheel.name)
    (w/'requirements.txt').write_text((ORIG/'requirements.txt').read_text().rstrip()+'\npyserial==3.5 --hash=sha256:'+sha(wheel)+'\n')
    for folder in (w,m):
        shutil.copyfile(HOME/'livewire.py',folder/'livewire.py')
        (folder/'target10.py').write_text(f"TRIAL='{tid}'\nBOOT='{info['boot_sha256']}'\n")
    (w/'bridge.py').write_text(render(windows()))
    (w/'README.txt').write_text(render((HOME/'Windows.md').read_text()),encoding='utf-8-sig',newline='\r\n')
    (w/'collector10.py').write_text(render((HOME/'collector10.py').read_text()))
    (m/'view10.py').write_text(render((HOME/'view10.py').read_text()))
    (m/'connect_live10.py').write_text(mac_client())
    launcher=m/'查看实时日志.command'
    launcher.write_text('''#!/bin/zsh
cd "${0:A:h}" || exit 1
export PYTHONUTF8=1
exec /usr/bin/python3 -B -u ./view10.py "$@"
''')
    launcher.chmod(0o700)
    files=sorted([p for p in w.rglob('*') if p.is_file() and p.name!='SHA256SUMS.txt'])
    assert len(files)==20 and all(not p.is_symlink() and b'BEGIN OPENSSH PRIVATE KEY' not in p.read_bytes() for p in files)
    manifest=w/'SHA256SUMS.txt'
    manifest.write_text(''.join(sha(p)+'  '+str(p.relative_to(w))+'\n' for p in files))
    z=out/(w.name+'.zip')
    with zipfile.ZipFile(z,'w',zipfile.ZIP_DEFLATED) as pack:
        for p in files+[manifest]:pack.write(p,p.relative_to(staging))
    with zipfile.ZipFile(z) as pack:
        assert len(pack.namelist())==21 and pack.testzip() is None
    print(sha(z),z)
if __name__=='__main__':build(*(Path(x).resolve() for x in sys.argv[1:]))
