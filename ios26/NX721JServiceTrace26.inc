// Observe existing IOKit requests only. Do not request a new match, enumerate
// iterators, retain the dictionary, change any return value or log client data.
extern "C" void nx6_emit(unsigned,int,uint64_t,uint64_t);
static unsigned nx9_seen, nx9_sampling;
extern "C" unsigned nx9_match_bits(void);
extern "C" unsigned nx9_match_bits(void)
{
    return __atomic_load_n(&nx9_seen,__ATOMIC_ACQUIRE);
}
extern "C" void nx9_loader_point(unsigned);
extern "C" void nx9_loader_point(unsigned when)
{
    __atomic_store_n(&nx9_sampling,1u,__ATOMIC_RELEASE);
    nx6_emit(0x150,0,when,nx9_match_bits());
}
extern "C" void nx9_observe(unsigned);
extern "C" void nx9_observe(unsigned bit)
{
    unsigned old=__atomic_fetch_or(&nx9_seen,bit,__ATOMIC_ACQ_REL);
    if (!(old&bit) && __atomic_load_n(&nx9_sampling,__ATOMIC_ACQUIRE))
        nx6_emit(0x151,0,bit,old|bit);
}
static bool nx9_exact_provider(OSDictionary *match)
{
    if (!match || !gIOProviderClassKey) return false;
    OSString *value=OSDynamicCast(OSString,match->getObject(gIOProviderClassKey));
    return value && value->isEqualTo("AppleMobileFileIntegrity");
}
