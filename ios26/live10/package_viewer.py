"""Attach a per-image viewer to a verified package. Windows stays on AutoCDC."""
import json, re, sys, shutil
from pathlib import Path
from package10 import mac_client, sha, HOME


def package(out):
    v=json.loads((out/'boot/verified.json').read_text())
    proof=json.loads((out/'checks/graphics.json').read_text())
    tid=v['trace']['trial_id']
    digest=sha(out/'boot/boot.img')
    profile=v['ram_trace']['profile']
    if not (re.fullmatch(r'RAM[1-9][0-9]{0,3}',profile) and re.fullmatch('[0-9a-f]{32}',tid)
            and tid==proof['trial_id']==v['ram_trace']['trial_id']
            and profile==proof['profile'] and digest==v['boot_sha256']==proof['boot_sha256']):
        raise ValueError('Viewer binding mismatch')
    d=out/'Mac-Live'
    d.mkdir()
    shutil.copyfile(HOME/'livewire.py',d/'livewire.py')
    (d/'target10.py').write_text(f"TRIAL='{tid}'\nBOOT='{digest}'\n")
    (d/'connect_live10.py').write_text(mac_client())
    text=(HOME/'view10.py').read_text().replace('RAM10 版 START.cmd','通用 AutoCDC 的 START.cmd').replace('RAM10',profile)
    (d/'view10.py').write_text(text)
    launcher=d/'查看实时日志.command'
    launcher.write_text('''#!/bin/zsh
cd "${0:A:h}" || exit 1
export PYTHONUTF8=1
exec /usr/bin/python3 -B -u ./view10.py "$@"
'''.replace('\\$','$'))
    launcher.chmod(0o700)


if __name__=='__main__':package(Path(sys.argv[1]).resolve())
