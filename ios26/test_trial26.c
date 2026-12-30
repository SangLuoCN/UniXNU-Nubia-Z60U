/* Host only. Exercise the existing boot loader on exact packaged inputs.
 * No kernel keys are installed or printed. No UEFI SMC or phone I/O. */
#define NX_R11
#define main nx_inputs
#include "test_loader26.c"
#undef main
#include "DarwinPacFixups.h"

static BOOLEAN unavailable(VOID *cookie, UINT8 *buffer) {
    (void)cookie;
    (void)buffer;
    return FALSE;
}
static BOOLEAN system_random(VOID *cookie, UINT8 *buffer) {
    (void)cookie;
    arc4random_buf(buffer, DARWIN_PAC_ENTROPY_BYTES);
    return TRUE;
}

int main(int argc,char **argv) {
    assert(argc==4 && nx_inputs(argc,argv)==0);
    UINTN n=0,bytes=0,offset=0,ram=SIZE_MAX,trust=SIZE_MAX,base=SIZE_MAX,span=SIZE_MAX;
    UINTN secondary=SIZE_MAX,trial=SIZE_MAX,scanout=SIZE_MAX;
    BOOLEAN packed=FALSE,used=FALSE;
    UINT64 w=0;
    UINT8 *adt=read_input(argv[1],&bytes),*kernel=read_input(argv[3],&n);
    assert(DarwinBootVerbose("rootdev=md0 -v"));
    assert(AdtNode(adt,bytes,&offset,0,3,&ram,&trust,&w,&packed,&base,&span,&secondary,&trial,&scanout));
#ifdef NX_SCANOUT_BACK_STRIDE
    assert(scanout!=SIZE_MAX && scanout<=bytes-ZORN_SCANOUT_WORDS*4);
    assert(IsZeroBuffer(adt+scanout,ZORN_SCANOUT_WORDS*4));
#endif
    assert(offset==bytes && w==(8ULL<<30) && trial!=SIZE_MAX && trial<=bytes-DARWIN_PAC_ENTROPY_BYTES);
    KERNEL k={0};DpaReport report;
    assert(ParseKernel(kernel,n,&k)==EFI_SUCCESS);
    assert(DpaProcess(kernel,n,k.Base,w,NULL,NULL,NULL,&report)==DPA_OK);
    puts("PASS real Mach-O and read-only PAC fixup preflight");
    UINT8 input[DARWIN_PAC_ENTROPY_BYTES],output[DARWIN_PAC_ENTROPY_BYTES];
    memcpy(input,adt+trial,sizeof(input));
    DarwinPacErase(adt+trial,sizeof(input));
    assert(IsZeroBuffer(adt+trial,sizeof(input)));
    assert(!DarwinPacSelectEntropy(output,unavailable,NULL,NULL,0,&used) && !used);
    assert(!DarwinPacSelectEntropy(output,unavailable,NULL,input,sizeof(input)-1,&used));
    assert(DarwinPacSelectEntropy(output,unavailable,NULL,input,sizeof(input),&used) && used);
    assert(IsZeroBuffer(input,sizeof(input)) && DarwinPacEntropyValid(output));
    DarwinPacErase(output,sizeof(output));
    assert(!DarwinPacSelectEntropy(output,unavailable,NULL,input,sizeof(input),&used));
    assert(IsZeroBuffer(output,sizeof(output)));
    for (unsigned i=0;i<5;++i) {
        arc4random_buf(input,sizeof(input));
        memset(input+i*16,0,16);
        assert(!DarwinPacSelectEntropy(output,unavailable,NULL,input,sizeof(input),&used));
        assert(IsZeroBuffer(input,sizeof(input)) && IsZeroBuffer(output,sizeof(output)));
    }
    arc4random_buf(input,sizeof(input));
    assert(DarwinPacSelectEntropy(output,system_random,NULL,input,sizeof(input),&used) && !used);
    assert(IsZeroBuffer(input,sizeof(input)));
    DarwinPacErase(output,sizeof(output));
    free(kernel);free(adt);
    puts("PASS R2 unavailable case refused, per-boot input accepted, hardware priority, zeroization, truncation and five invalid inputs");
}
