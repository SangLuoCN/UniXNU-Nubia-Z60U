"""Windows RAM10 COM receiver. Only a pre-bound boot can start collection."""
import base64, hashlib, json, os, re, threading, time
from pathlib import Path
from livewire import Decoder,Display,MAX
from nximage import Refused,require
import target10 as target

def choose(ports,trial):
    identity='NX10'+trial.upper()
    hits=[p.device for p in ports if (p.vid,p.pid)==(0x1209,1)
          and (p.serial_number or '').upper()==identity
          and re.fullmatch(r'COM[1-9][0-9]{0,4}',p.device or '')]
    require(len(hits)<=1,'Ambiguous RAM10 serial device')
    return hits[0] if hits else None

def enumerate_ports():
    from serial.tools.list_ports import comports
    return comports()

def open_port(name):
    import serial
    port=serial.Serial(port=None,baudrate=115200,bytesize=8,parity='N',stopbits=1,
                       timeout=0.25,write_timeout=0.25,rtscts=False,dsrdtr=False)
    port.port=name
    port.rts=False
    # Win32 pyserial purges RX during open. Keep DTR low until after it.
    port.dtr=False
    port.open()
    try:
        time.sleep(.12)
        port.dtr=True
    except Exception:
        port.close()
        raise
    return port

class Recorder:
    def __init__(self,state,ports=enumerate_ports,opener=open_port):
        self.folder=Path(state)/'logs'/target.TRIAL
        self.raw=self.folder/'cdc.raw'
        self.ports=ports;self.opener=opener
        self.lock=threading.Lock()
        self.ready=threading.Event()
        self.cancel=threading.Event()
        self.runner=None
        self.status='archived' if self.raw.is_file() else 'idle'
        self.decoder=Decoder(target.TRIAL)
        self.display=Display()
        self.hash=hashlib.sha256()
        self.note=''
        if self.status=='archived':
            require(not self.raw.is_symlink() and self.raw.stat().st_size<=MAX,'Unexpected archive')
            self.hash.update(self.raw.read_bytes())
    def set_status(self,state,note=''):
        with self.lock:
            self.status=state;self.note=note
        print('RAM10 CDC',state,note,flush=True)
    def start(self):
        require(self.runner is None and self.status=='idle','This trial already has a capture')
        self.runner=threading.Thread(target=self.run,name='RAM10 serial capture',daemon=True)
        self.runner.start()
        if not self.ready.wait(6) or self.status not in ('waiting','connected','receiving'):
            self.cancel.set()
            raise Refused('RAM10 listener could not start; no boot sent')
    def run(self):
        try:
            self.folder.mkdir(parents=True,exist_ok=False)
            with self.raw.open('xb',buffering=0) as raw, (self.folder/'frames.jsonl').open('x',encoding='utf-8') as events:
                end=time.monotonic()+360
                while time.monotonic()<end:
                    if self.cancel.is_set():return self.set_status('cancelled')
                    ports=list(self.ports())
                    name=choose(ports,target.TRIAL)
                    observed=sum((p.vid,p.pid)==(0x1209,1) for p in ports)
                    if not name:
                        note='identity mismatch' if observed else 'no matching VID/PID COM port'
                        if self.note!=note:self.set_status('waiting',note)
                    if not self.ready.is_set():
                        if name:self.set_status('waiting','identified')
                        self.ready.set()
                    if name:
                        try:
                            port=self.opener(name)
                        except OSError as exc:
                            note='COM open failed: '+type(exc).__name__
                            if note!=self.note:self.set_status('waiting',note)
                            self.cancel.wait(.4)
                            continue
                        with port:
                            self.set_status('connected',name)
                            return self.receive(port,raw,events)
                    self.cancel.wait(.3)
                self.set_status('timeout','360s: '+self.note)
        except Exception as exc:
            self.set_status('error',type(exc).__name__+(': '+str(exc)[:120] if isinstance(exc,(ValueError,Refused)) else ''))
        finally:
            self.ready.set()
            if self.raw.is_file() and not self.raw.is_symlink():
                with (self.folder/'summary.json').open('x',encoding='utf-8') as f:
                    json.dump(dict(trial=target.TRIAL,boot_sha256=target.BOOT,state=self.status,note=self.note,
                        sha256=self.hash.hexdigest(),frames=self.decoder.frames-(self.decoder.start_frame or 0),events=self.decoder.events-(self.decoder.start_event or 0),
                        first_frame=self.decoder.start_frame,missing_events=self.decoder.start_event,skipped=self.decoder.skipped,
                        lost=self.decoder.lost,retained_lost=self.decoder.retained,closed=self.decoder.closed),f,indent=2)
    def receive(self,port,raw,events):
        deadline=time.monotonic()+1860
        silence=time.monotonic()+45
        sync=time.monotonic()
        while time.monotonic()<deadline and not self.cancel.is_set():
            block=port.read(4096)
            if not block:
                if time.monotonic()>silence:
                    self.set_status('incomplete','No serial data for 45s')
                    return
                continue
            silence=time.monotonic()+45
            with self.lock:
                require(raw.tell()+len(block)<=MAX,'CDC size limit')
                require(raw.write(block)==len(block),'Short CDC file write')
                self.hash.update(block)
            for frame in self.decoder.feed(block):
                if self.status!='receiving':self.set_status('receiving','verified frame %d, earlier events unavailable %d'%(frame['frame'],self.decoder.start_event))
                events.write(json.dumps(frame,separators=(',',':'))+'\n')
                events.flush()
                for text in self.display.render(frame):print(text,flush=True)
            if self.decoder.closed or time.monotonic()-sync>5:
                os.fsync(raw.fileno());sync=time.monotonic()
            if self.decoder.closed:
                self.set_status('closed' if not (self.decoder.lost or self.decoder.start_frame or self.decoder.skipped) else 'loss')
                return
        self.set_status('incomplete','Time limit or cancelled')
    def fetch(self,sha,offset):
        require(sha==target.BOOT and 0<=offset<=MAX,'Unknown trial or offset')
        with self.lock:
            size=0;body=b''
            if self.raw.is_file():
                require(not self.raw.is_symlink(),'Invalid raw archive')
                with self.raw.open('rb') as f:
                    size=os.fstat(f.fileno()).st_size
                    require(size<=MAX,'Oversize archive')
                    f.seek(offset);body=f.read(32768)
            require(offset<=size,'Past end of capture')
            return dict(sha256=sha,trial=target.TRIAL,offset=offset,size=size,state=self.status,note=self.note,
                        data=base64.b64encode(body).decode('ascii'),raw_sha256=self.hash.hexdigest())
