"""Build the image-independent Windows V3 CDC extension, using the pinned offline wheels."""
from pathlib import Path
import sys, shutil, zipfile
from package10 import ORIG, HOME, BASE, sha, swap, windows


def image_check():
    s=(ORIG/'nximage.py').read_text()
    s=swap(s,'def check(path, expected=None):',
           'from cdc_identity import Identity\n\ndef check(path, expected=None, trial=None):')
    s=swap(s,'    size = path.stat().st_size','    identity=Identity(require,trial)\n    size = path.stat().st_size')
    s=swap(s,'            if fat_part:', '            if fat_part:\n                identity.update(fat_part)')
    return swap(s,'return dict(bytes=size,','return dict(**identity.result(), bytes=size,')


def recorder():
    s=(HOME/'collector10.py').read_text()
    s=swap(s,'import target10 as target','')
    s=swap(s,"def choose(ports,trial):\n    identity='NX10'+trial.upper()","def choose(ports,identity):")
    s=swap(s,'def __init__(self,state,ports=enumerate_ports,opener=open_port):',
           'def __init__(self,state,binding,ports=enumerate_ports,opener=open_port):\n        self.target=binding')
    s=swap(s,'name=choose(ports,target.TRIAL)','name=choose(ports,self.target.serial)')
    return s.replace('target.TRIAL','self.target.TRIAL').replace('target.BOOT','self.target.BOOT').replace('RAM10','automatic')


def bridge():
    s=windows()
    s=swap(s,'import profile_store,collector10,target10','import profile_store,auto_cdc')
    s=swap(s,'self.live=collector10.Recorder(state)','self.live=auto_cdc.Captures(state)\n        self.binding=None')
    s=swap(s,'cdc_version=10, cdc_trial=target10.TRIAL, cdc_boot=target10.BOOT, cdc_state=self.live.status,',
           '**self.live.status(), staged_cdc_trial=self.binding if self.sha else None,')
    s=swap(s,'            self.sha = sha','            self.binding = info.get("cdc_trial")\n            self.sha = sha')
    s=swap(s,'data = check(self.image,sha)','data = check(self.image,sha,self.binding)')
    s=swap(s,'info = check(self.image,sha)','info = check(self.image,sha,self.binding)')
    s=swap(s,'                if sha==target10.BOOT:\n                    self.live.start()',
           '''                require(info.get("cdc_trial")==self.binding, "CDC staging changed")
                recorder=self.live.start(info)
                if recorder is not None:''')
    s=swap(s,'self.live.cancel.set()','recorder.cancel.set()')
    return s.replace('RAM10 CDC','automatic CDC')


def build(dest):
    src=BASE/'.local-build/nx26/live5/pyserial-3.5-py2.py3-none-any.whl'
    root=dest/'NX721J-LAN-V3-AutoCDC'
    for line in (ORIG/'SHA256SUMS.txt').read_text().splitlines():
        h,n=line.split('  ',1)
        if sha(ORIG/n)!=h:raise ValueError('Original V3 file changed '+n)
    if sha(src)!='c4451db6ba391ca6ca299fb3ec7bae67a5c55dde170964c7a14ceefec02f2cf0':
        raise ValueError('Wrong pyserial wheel')
    root.mkdir(parents=True)
    for name in ('START.cmd','SETUP.cmd','profile_store.py','mac_key.pub'):
        shutil.copyfile(ORIG/name,root/name)
    shutil.copytree(ORIG/'wheels',root/'wheels')
    shutil.copyfile(src,root/'wheels'/src.name)
    (root/'requirements.txt').write_text((ORIG/'requirements.txt').read_text().rstrip()+'\npyserial==3.5 --hash=sha256:'+sha(src)+'\n')
    for name in ('cdc_identity.py','auto_cdc.py','livewire.py'):
        shutil.copyfile(HOME/name,root/name)
    for name,body in [('nximage.py',image_check()),('collector10.py',recorder()),('bridge.py',bridge())]:
        compile(body,name,'exec')
        (root/name).write_text(body)
    (root/'README.txt').write_text((HOME/'AutoCDC.md').read_text(),encoding='utf-8-sig',newline='\r\n')
    files=sorted(p for p in root.rglob('*') if p.is_file())
    if any(p.is_symlink() or b'BEGIN OPENSSH PRIVATE KEY' in p.read_bytes() for p in files):raise ValueError('Unexpected input')
    manifest=root/'SHA256SUMS.txt'
    manifest.write_text(''.join(sha(p)+'  '+p.relative_to(root).as_posix()+'\n' for p in files))
    archive=root.with_suffix('.zip')
    with zipfile.ZipFile(archive,'x',zipfile.ZIP_DEFLATED) as z:
        for p in files+[manifest]: z.write(p,p.relative_to(dest))
    with zipfile.ZipFile(archive) as z:
        if z.testzip() or len(z.namelist())!=len(files)+1:raise ValueError('Archive validation failed')
    print(sha(archive),archive)


if __name__=='__main__':build(Path(sys.argv[1]).resolve())
