"""Exercise the generated checkpoint: only readback-verified acknowledgement permits progress."""
from pathlib import Path
import sys,subprocess,tempfile
s=Path(sys.argv[1]).read_text()
a=s.index('extern "C" bool nx31Checkpoint(');b=s.index('\n}\n',a)+3
body=s[a:b]
code=r"""
#include <cassert>
#include <cstdint>
#include <cstdio>
static unsigned nx31Ack,nxStarted=1,nxStopped,nx32Wanted,nx32Forced;
static uint64_t now;
static bool preempt=true,irq=false,enabled=true;
static unsigned enqueueCount,sleeps,errors,ticket=17,ackAfter=3,stopAfter;
static bool preemption_enabled(){return preempt;}
static bool ml_at_interrupt_context(){return irq;}
static bool ml_get_interrupts_enabled(){return enabled;}
static uint64_t mach_absolute_time(){return now;}
static void absolutetime_to_nanoseconds(uint64_t n,uint64_t *out){*out=n;}
static void IOSleep(unsigned n){
 assert(n==1);++sleeps;now+=1000000;
 if(sleeps==ackAfter)nx31Ack=ticket;
 if(sleeps==stopAfter)nxStopped=1;
}
static unsigned nx31Enqueue(unsigned c,int error,uint64_t a,uint64_t b){
 assert(c==0x240 && !error && a==1 && b==2);++enqueueCount;return ticket;
}
static void nx6_emit(unsigned c,int error,uint64_t a,uint64_t b){
 if(c==0x246){assert(!error && a==(uint64_t(0x240)<<32|ticket) && uint32_t(b)>=ticket);return;}
 assert(c==0x244 && error==-1 && a==(uint64_t(0x240)<<32|ticket) && b==nx31Ack);++errors;
}
"""+body+r"""
static void reset(){
 nx32Wanted=nx32Forced=0;nx31Ack=0;nxStarted=1;nxStopped=0;now=0;preempt=true;irq=false;enabled=true;
 enqueueCount=sleeps=errors=0;ticket=17;ackAfter=3;stopAfter=0;
}
int main(){
 reset();assert(nx31Checkpoint(0x240,1,2) && sleeps==3 && !errors);
 reset();nx31Ack=17;assert(nx31Checkpoint(0x240,1,2) && !sleeps);
 reset();ticket=0;assert(!nx31Checkpoint(0x240,1,2) && !sleeps);
 reset();ackAfter=0;assert(!nx31Checkpoint(0x240,1,2) && sleeps==500 && errors==1);
 reset();stopAfter=2;assert(!nx31Checkpoint(0x240,1,2) && sleeps==2 && !errors);
 for(unsigned i=0;i<6;i++){
  reset();
  if(i==0)preempt=false;if(i==1)irq=true;if(i==2)enabled=false;
  if(i==3)nxStarted=0;if(i==4)nxStopped=1;
  assert(!nx31Checkpoint(i==5?0x246:0x240,1,2) && !enqueueCount && !sleeps);
 }
 puts("PASS verified ACK only, unqueued event, stopped writer, 500ms bound, disabled scheduling, IRQ and unknown checkpoint refusal");
}
"""
with tempfile.TemporaryDirectory() as tmp:
 p=Path(tmp);exe=p/'test'
 subprocess.run(['xcrun','clang++','-x','c++','-std=c++17','-O1','-fsanitize=address,undefined','-fno-sanitize-recover=all','-','-o',exe],input=code.encode(),check=True)
 subprocess.run([exe],check=True)
# The persisted ACK is written only after the original write AND readback.
a=s.index('static bool nxWriteLocked(');b=s.index('#include "NX721JMilestones26.h"',a)
writer=s[a:b]
assert writer.index('memcmp(nxReadback,&nxFrame,sizeof(nxFrame))')<writer.index('__atomic_store_n(&nx31Ack')
assert writer.index('nxFirst+=nxFrame.count')<writer.index('__atomic_store_n(&nx31Ack')
assert 'gHost.lock' not in body and 'nxWriteLocked' not in body and 'hostScsi' not in body
print('PASS checkpoint has no storage I/O or storage lock; ACK follows original readback')
