"""Exercise the shipping forced-flush decision with the ordinary prompt budget exhausted."""
from pathlib import Path
import sys,tempfile,subprocess
s=Path(sys.argv[1]).read_text();a=s.index('        const unsigned wanted=');b=s.index('            memset(&nxFrame',a)
block=s[a:b]
code=r"""
#include <cassert>
#include <cstdint>
#include <cstdio>
static unsigned nx32Wanted,nx31Ack,nx32Forced,nxFirst;
struct Schedule {unsigned calls=0;bool flush(bool regular,bool){++calls;return regular;}} schedule;
static bool decide(unsigned count,bool regular,bool priority){
 bool flushed=false;
"""+block+r"""
 flushed=true;
 }
 return flushed;
}
int main(){
 nxFirst=10;nx31Ack=10;nx32Wanted=11;
 assert(decide(1,false,true) && nx32Forced==1 && !schedule.calls);
 for(unsigned i=1;i<4;i++)assert(decide(1,false,true));
 assert(nx32Forced==4);
 assert(!decide(1,false,true) && nx32Forced==4);
 assert(decide(1,true,true) && nx32Forced==4);
 nx32Forced=0;nx32Wanted=15;
 assert(!decide(3,false,true) && !nx32Forced);
 assert(!decide(0,false,true) && !nx32Forced);
 nx31Ack=15;assert(!decide(5,false,true) && !nx32Forced);
 static_assert(2+(295000000+749999)/750000+10240/125+24+4<512);
 puts("PASS separate four-frame reserve, exhausted ordinary quota, prefix coverage, no empty force, ACK and 512-page bound");
}
"""
with tempfile.TemporaryDirectory() as tmp:
 p=Path(tmp)/'test'
 subprocess.run(['xcrun','clang++','-x','c++','-std=c++17','-O1','-fsanitize=address,undefined','-fno-sanitize-recover=all','-','-o',p],input=code.encode(),check=True)
 subprocess.run([p],check=True)
