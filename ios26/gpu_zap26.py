"""RAM18. Reuse K80's owner snapshots, never issue a second command or query."""
from capture26 import swap

def instrument(out):
    p=out/'NX721JGen7DarwinBoardOwner.cpp'
    s=p.read_text()
    for name,var,n,code,body in (
        ('Zap','zap',14,'zap',"""
                    unsigned q[12]{};
                    zorn26_native_zap_context(q);
                    nx6_emit(0x1fc,int(o[0]),pair(o[1],o[2]),pair(o[12],o[13]));
                    nx6_emit(0x1fd,int(o[3]),pair(o[4],o[5]),pair(q[0],q[1]));
                    nx6_emit(0x1fe,0,pair(q[3],q[4]),pair(q[5],q[6]));
                    nx6_emit(0x1ff,0,pair(q[7],q[2]),pair(o[6],o[7]));"""),
        ('Bootstrap','complete',16,'bootstrap',"""
                    nx6_emit(0x200,int(o[0]),pair(o[1],o[2]),pair(o[3],o[6]));
                    nx6_emit(0x201,int(o[9]),pair(o[4],o[5]),pair(o[10],o[11]));"""),
        ('Runtime','attached',24,'runtime',"""
                    nx6_emit(0x202,int(o[0]),pair(o[2],o[3]),pair(o[4],o[10]));"""),
        ('KnownImage','image',32,'known_image',"""
                    nx6_emit(0x203,int(o[0]),pair(o[1],o[2]),pair(o[6],o[7]));
                    nx6_emit(0x204,int(o[23]),pair(o[15],o[16]),pair(o[4],o[5]));""")):
        anchor=f'Zorn26Record{name}Result({var});'
        s=swap(s,anchor,anchor+"""
                    {
                    const auto pair=[](unsigned hi,unsigned lo){return (uint64_t(hi)<<32)|lo;};
                    unsigned o[%d]{};
                    zorn26_native_%s_observation(o);"""%(n,code)+body+"""
                    }
                    """)
        s='extern "C" void zorn26_native_%s_observation(unsigned (&)[%d]);\n'%(code,n)+s
    p.write_text('extern "C" void zorn26_native_zap_context(unsigned (&)[12]);\n'+s)

def diagnostics(d,s):
    # Publish a single atomic word. The USB worker never takes the UFS lock,
    # touches the trace writer queue, or reads the writer's non-atomic slot.
    s=swap(s,'#include "NX721JCdc5.inc"', '''static uint64_t nx18Stage;
static void nx18Progress(unsigned stage) {
    __atomic_store_n(&nx18Stage,(uint64_t(stage)<<32)|nx6Slot,__ATOMIC_RELEASE);
}
#include "NX721JCdc5.inc"''')
    for step,anchor in enumerate((
        'if (!nx10_blank()) {','const uint64_t now=nxTime();','nxRamSample();',
        'if (!nxContext()) break;', 'IOLockLock(gHost.lock);\n            bool wrote=nxWriteLocked();',
        'if (!nxContext() || nx6Issued || nx6Slot>=NxTrace::Count ||',
        'const uint32_t lba=NxTrace::Base+nx6Slot;', 'nx6Issued=true;', 'nx6Issued=false;',
        'nxPrevious=nxFrame.checksum;', 'IOSleep(schedule.pollMs(now));'),1):
        s=swap(s,anchor,'nx18Progress('+str(step)+'); '+anchor)
    p=d/'NX721JCdc5.inc'
    t=swap(p.read_text(),'    if (__atomic_load_n(&nxStopped,__ATOMIC_ACQUIRE) && nxTime()>=nextSample) {','''    // Count swaps and completed pixel writes even if UFS never returns.
    static uint64_t nextLive;
    const uint64_t now=nxTime();
    if (now>=nextLive) {
        nextLive=now+5000000ULL;
        uint64_t swaps=0,writes=0;
        houji_framebuffer_counts(&swaps,&writes);
        nxUsbPush(0x205,0,swaps,writes);
        nxUsbPush(0x206,0,__atomic_load_n(&nx18Stage,__ATOMIC_ACQUIRE),
                  __atomic_load_n(&nxStopped,__ATOMIC_ACQUIRE));
    }
    if (__atomic_load_n(&nxStopped,__ATOMIC_ACQUIRE) && now>=nextSample) {''')
    p.write_text(t)
    return s
