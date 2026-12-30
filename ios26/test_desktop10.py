"""Host-only RAM10 tests. No device access. Use the journal-replayed preference and saved RAM9 capture."""
from pathlib import Path
import sys,tempfile,subprocess as sp,plistlib,hashlib,zlib,json,types
from unittest.mock import patch
from desktop10 import HERE
package,plugin,basepref,record9=map(lambda s:Path(s).resolve(),sys.argv[1:])
sys.path.insert(0,str(package/'Mac-Live'))
import livewire,target10
inc=package/'source/emitted'
test=r'''
#include <CommonCrypto/CommonDigest.h>
#include <string.h>
#include <stdio.h>
#include <assert.h>
#include "NX721JCdcReady10.h"
static int nx10Digest(const unsigned char *p,size_t n,const unsigned char *v) {
 unsigned char out[32]; CC_SHA256(p,(CC_LONG)n,out);return !memcmp(out,v,32);
}
#include "NX721JLocale10.h"
int main(void) {
 unsigned char p[NX10New]={0};
 assert(fread(p,1,NX10Old,stdin)==NX10Old);
 assert(!nx10Merge(p,NX10Old-1,sizeof(p)));
 assert(!nx10Merge(p,NX10Old,NX10New-1));
 p[35]^=1;assert(!nx10Merge(p,NX10Old,sizeof(p)));p[35]^=1;
 assert(nx10Merge(p,NX10Old,sizeof(p)));
 assert(!nx10Merge(p,NX10New,sizeof(p)));
 assert(fwrite(p,1,sizeof(p),stdout)==sizeof(p));
 Nx10Dtr d={0};
 assert(!nx10_dtr_ready(&d,0,1,0,750));
 assert(!nx10_dtr_ready(&d,1,1,10,750));
 assert(!nx10_dtr_ready(&d,1,1,759,750));
 assert(!nx10_dtr_ready(&d,1,0,760,750));
 assert(!nx10_dtr_ready(&d,1,1,800,750));
 assert(!nx10_dtr_ready(&d,1,1,1549,750));
 assert(nx10_dtr_ready(&d,1,1,1550,750));
 assert(!nx10_dtr_ready(&d,1,1,900,750));
 assert(!nx10_dtr_ready(&d,0,1,3000,750));
}
'''
with tempfile.TemporaryDirectory() as tmp:
 d=Path(tmp);(d/'test.c').write_text(test)
 sp.run(['xcrun','clang','-fsanitize=address,undefined','-fno-sanitize-recover=all','-iquote',inc,'-iquote',plugin,'-o',d/'test',d/'test.c'],check=True)
 old=basepref.read_bytes(); after=sp.check_output([d/'test'],input=old)
 prefs=plistlib.loads(after)
 assert prefs==dict(plistlib.loads(old),AppleLanguages=['zh-Hans-CN','zh-Hans','en'],AppleLocale='zh_CN')
 (d/'test.plist').write_bytes(after)
 sp.run(['plutil','-lint','-s',d/'test.plist'],check=True)
 print('PASS exact locale merge, native plist lint, preserved original fields, wrong digest, size and repeated apply refusal')
 print('PASS DTR low/high, churn, deconfiguration, restart of 750 ms delay, timer rollback')
def frame(i,j,tid=target10.TRIAL):
 payload=b'' if not i else livewire.EVENT.pack(10*i,0x1c4,0,(1<<48)|(4<<32)|30,1)
 h=livewire.HEADER.pack(b'NXLIVE05',bytes.fromhex(tid),i,j,len(payload)//32,0,10*i,2 if i==0 else 1 if i==3 else 0,0,0,0)
 return h[:60]+livewire.struct.pack('<I',zlib.crc32(h+payload))+payload
complete=frame(0,0)+frame(1,0)+frame(2,1)+frame(3,2)
for n in (1,2,63,64,512,4096):
 d=livewire.Decoder(target10.TRIAL)
 result=[f for i in range(0,len(complete),n) for f in d.feed(complete[i:i+n])]
 assert len(result)==4 and d.start_frame==d.skipped==0
 d.finish()
for cut in range(1,160):
 d=livewire.Decoder(target10.TRIAL)
 result=list(d.feed(complete[cut:]))
 assert d.closed and result[0]['frame']==(1 if cut<=64 else 2)
 try:d.finish()
 except ValueError:pass
 else:raise AssertionError('prefix missing not reported')
prefix=(record9/'cdc.raw').read_bytes()
assert hashlib.sha256(prefix).hexdigest()=='403072ba8d841928a0d2f5ab8420196aeb4f8ffb6180910e081d389a9b0afdd1'
raw=prefix+(record9/'resume-1/cdc.raw').read_bytes()
prev=livewire.Decoder('2c440620fc254cc9c88eb0e8125bc6c1')
rows=[f for i in range(0,len(raw),63) for f in prev.feed(raw[i:i+63])]
assert prev.skipped==1698 and prev.start_frame==2 and prev.start_event==55 and len(rows)>=210
print('PASS original RAM9 CRC stream, skipped',prev.skipped,'bytes,',len(rows),'valid frames, explicitly missing',prev.start_event,'events')
for bad in (raw,frame(0,0,'0'*32),complete[:-1]+b'Z',frame(0,0)+frame(3,2),b'A'*7000):
 try:list(livewire.Decoder(target10.TRIAL).feed(bad))
 except ValueError:pass
 else:raise AssertionError('corrupt or foreign CDC stream accepted')
print('PASS HELLO at offset zero, 159 partial offsets, wrong trial, corrupt CRC, post-lock sequence gaps, scan budget')
