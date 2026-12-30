"""One signed-off V3 upload, one CDC identity. No commands are read from the image."""
from dataclasses import dataclass
import os
from pathlib import Path
import re
from nximage import require
import collector10


@dataclass(frozen=True)
class Target:
    BOOT: str
    TRIAL: str
    serial: str

    def __post_init__(self):
        require(re.fullmatch('[0-9a-f]{64}', self.BOOT) and
                re.fullmatch('[0-9a-f]{32}', self.TRIAL) and self.TRIAL != '0'*32 and
                re.fullmatch('NX[1-9][0-9]{0,3}'+self.TRIAL.upper(), self.serial),
                'Invalid CDC binding')


class Captures:
    def __init__(self, state, recorder=collector10.Recorder):
        self.state = Path(state)
        self.index = self.state/'cdc-by-sha256'
        self.index.mkdir(exist_ok=True)
        require(not self.index.is_symlink(), 'Invalid capture index')
        self.recorder = recorder
        self.current = None

    def status(self):
        r = self.current
        return dict(cdc_version=12, cdc_auto=True,
                    cdc_trial=r.target.TRIAL if r else None, cdc_boot=r.target.BOOT if r else None,
                    cdc_state=r.status if r else 'idle')

    def start(self, info):
        prev = self.current
        require(not (prev and prev.runner and prev.runner.is_alive()),
                'Previous capture is active. Wait for its completion before boot.')
        if not info.get('cdc_trial'):
            return None
        target = Target(info['sha256'], info['cdc_trial'], info['cdc_serial'])
        index = self.index/target.BOOT
        require(not index.exists(), 'CDC identity already reserved')
        r = self.recorder(self.state, target)
        require(not r.folder.exists() and not r.folder.is_symlink(), 'CDC trial already archived')
        # No recorder can be rebound. Only its owning thread closes the COM port.
        r.start()
        try:
            with index.open('x', encoding='ascii') as f:
                f.write(target.TRIAL+' '+target.serial+'\n')
                f.flush()
                os.fsync(f.fileno())
        except Exception:
            r.cancel.set()
            raise
        self.current = r
        return r

    def fetch(self, sha, offset):
        require(re.fullmatch('[0-9a-f]{64}', sha), 'Invalid digest')
        current = self.current
        if current and current.target.BOOT == sha:
            return current.fetch(sha, offset)
        path = self.index/sha
        require(path.is_file() and not path.is_symlink() and path.stat().st_size<=96,
                'Unknown capture')
        fields = path.read_text(encoding='ascii').split()
        require(len(fields)==2,'Invalid capture index')
        r = self.recorder(self.state, Target(sha,*fields))
        require(r.status=='archived','Capture not available')
        return r.fetch(sha, offset)
