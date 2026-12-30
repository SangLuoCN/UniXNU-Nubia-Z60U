// Every exec attempt is already logged. Pair successful new scene processes
// with the next observed display write, without reusing first-generation PIDs.
extern "C" void houji_framebuffer_counts(uint64_t *,uint64_t *);
static unsigned nx10Generation[14];
static uint64_t nx10PriorWrites[14];
static uint64_t nx10Pending[14];
extern "C" void nx10_service_exec(unsigned service,int pid,int status) {
    if(status || (service!=2 && service!=3 && service!=11 && service!=13))return;
    const unsigned gen=__atomic_add_fetch(&nx10Generation[service],1u,__ATOMIC_RELAXED);
    uint64_t swaps=0,writes=0;
    houji_framebuffer_counts(&swaps,&writes);
    const uint64_t id=(uint64_t(gen)<<32)|uint32_t(pid);
    __atomic_store_n(&nx10PriorWrites[service],writes,__ATOMIC_RELAXED);
    __atomic_store_n(&nx10Pending[service],id,__ATOMIC_RELEASE);
    nx6_emit(0x1c1,0,service,id);
}
static void nx10UiSample(uint64_t writes) {
    static const unsigned keys[]={2,3,11,13};
    for(unsigned k:keys) {
        uint64_t id=__atomic_load_n(&nx10Pending[k],__ATOMIC_ACQUIRE);
        if(id && writes>__atomic_load_n(&nx10PriorWrites[k],__ATOMIC_RELAXED) &&
           __atomic_compare_exchange_n(&nx10Pending[k],&id,0ULL,false,__ATOMIC_ACQ_REL,__ATOMIC_ACQUIRE))
            nx6_emit(0x1c2,0,k,id);
    }
}
