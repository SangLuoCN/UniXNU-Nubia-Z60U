// Called from decmpfs_init in the same XNU unit as the stock type 1 registration.
#include "NX721JDecmpfs26.inc"
extern void nx6_emit(unsigned, int, uint64_t, uint64_t);
static int nx7_registration_rc[3];
static unsigned nx7_reports;
void nx7_report_registration(void);
void nx7_report_registration(void)
{
    const unsigned types[]={4,9,14};
    for (unsigned i=0;i<3;i++) nx6_emit(0x130,nx7_registration_rc[i],types[i],0);
    __atomic_store_n(&nx7_reports,1u,__ATOMIC_RELEASE);
}
static unsigned nx7_seen[3][4];
static unsigned nx7_faults[3][4];
static void nx7_result(unsigned op, decmpfs_header *h, int error, uint64_t count)
{
    if (!__atomic_load_n(&nx7_reports,__ATOMIC_ACQUIRE)) return;
    unsigned i = h->compression_type == 4 ? 0 : h->compression_type == 9 ? 1 : 2;
    unsigned seq = __atomic_add_fetch(error ? &nx7_faults[op][i] : &nx7_seen[op][i], 1, __ATOMIC_RELAXED);
    if (seq == 1 || (error && !(seq & (seq-1))) || !(seq & 4095u))
        nx6_emit(0x130+op,error,((uint64_t)h->compression_type<<32) | seq,count);
}
static int nx7_validate(vnode_t vp, vfs_context_t ctx, decmpfs_header *h)
{
    int error = nx7_check(vp,ctx,h);
    if (h) nx7_result(1,h,error,h->uncompressed_size);
    return error;
}
static int nx7_get(vnode_t vp,vfs_context_t ctx,decmpfs_header *h,off_t offset,
                   user_ssize_t size,int nvec,decmpfs_vector *v,uint64_t *got)
{
    int error=nx7_fetch(vp,ctx,h,offset,size,nvec,v,got);
    if (h) nx7_result(2,h,error,error ? (uint64_t)offset : *got);
    return error;
}
SECURITY_READ_ONLY_EARLY(static decmpfs_registration) nx7_reader = {
    .decmpfs_registration = DECMPFS_REGISTRATION_VERSION,
    .validate = nx7_validate,
    .fetch = nx7_get,
};
static void nx7_register(void)
{
    static const uint32_t types[]={4,9,14};
    for (unsigned i=0;i<3;++i) {
        int rc=register_decmpfs_decompressor(types[i],&nx7_reader);
        nx7_registration_rc[i]=rc;
        if (rc) printf("NX721J R7 decmpfs type %u registration failed (%d)\n",types[i],rc);
    }
}
