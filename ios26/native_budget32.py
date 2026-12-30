"""Reserve a bounded readback checkpoint budget independently of ordinary boot prompts."""
from capture26 import swap

def display(text):
 return swap(text,'''    static unsigned attempts;static bool started;
    const unsigned attempt=++attempts;
    const bool checkpoint=!started || attempt<=8u;''','''    static bool started;
    const bool checkpoint=!started;''')

def store(d,text):
 text=swap(text,'static unsigned nx31Ack;','static unsigned nx31Ack;\nstatic unsigned nx32Wanted,nx32Forced;')
 text=swap(text,'        if (schedule.flush(regular,priority)) {','''        const unsigned wanted=__atomic_load_n(&nx32Wanted,__ATOMIC_ACQUIRE);
        const bool checkpoint=!regular && count && wanted>__atomic_load_n(&nx31Ack,__ATOMIC_ACQUIRE) &&
            nxFirst+count>=wanted && __atomic_load_n(&nx32Forced,__ATOMIC_RELAXED)<4u;
        if(checkpoint)__atomic_fetch_add(&nx32Forced,1u,__ATOMIC_RELAXED);
        if (checkpoint || schedule.flush(regular,priority)) {''')
 text=swap(text,'    if(!ticket)return false;','    if(!ticket)return false;\n    __atomic_store_n(&nx32Wanted,ticket,__ATOMIC_RELEASE);')
 text=swap(text,'        if(__atomic_load_n(&nx31Ack,__ATOMIC_ACQUIRE)>=ticket)return true;','''        const unsigned ack=__atomic_load_n(&nx31Ack,__ATOMIC_ACQUIRE);
        if(ack>=ticket){
            nx6_emit(0x246,0,(uint64_t(code)<<32)|ticket,
                (uint64_t(__atomic_load_n(&nx32Forced,__ATOMIC_RELAXED))<<32)|ack);
            return true;
        }''')
 p=d/'NX721JMilestones26.h'
 p.write_text(swap(p.read_text(),'NxTrace::MaxEvents / NxTrace::Capacity + ExtraLimit < NxTrace::Count',
   'NxTrace::MaxEvents / NxTrace::Capacity + ExtraLimit + 4 < NxTrace::Count'))
 return text
