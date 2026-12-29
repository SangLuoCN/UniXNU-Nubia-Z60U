/* Host regression for the exact opt-in postcondition and the current loader ABI. */
#define NX_R11
#define main previous_inputs
#include "test_loader26.c"
#undef main
#include "DarwinPacFixups.h"
#include <setjmp.h>

typedef int kern_return_t;
typedef uint64_t TCCapabilities_t;
#define KERN_SUCCESS 0
static jmp_buf failed;
static int result;
static uint32_t expected;
static unsigned calls;
static kern_return_t static_trust_cache_capabilities(
    uint32_t *count, TCCapabilities_t *first, TCCapabilities_t *second) {
    assert(*count == 0 && *first == 0 && *second == 0);
    ++calls;
    *count = expected;
    return result;
}
#define panic(...) longjmp(failed, 1)
static void check_loaded(void)
#include "NX721JNativeTrust26.inc"
#undef panic

static int rejected(int status, uint32_t count) {
    result = status;
    expected = count;
    if (setjmp(failed)) return 1;
    check_loaded();
    return 0;
}

static BOOLEAN unavailable(VOID *cookie, UINT8 *output) { (void)cookie; (void)output; return FALSE; }

int main(int argc, char **argv) {
    assert(argc == 2);
    assert(DarwinBootVerbose("rootdev=md0 -v"));
    UINT8 keys[DARWIN_PAC_ENTROPY_BYTES];
    BOOLEAN used = FALSE;
    assert(!DarwinPacSelectEntropy(keys,unavailable,NULL,NULL,0,&used));
    assert(rejected(0,0) && rejected(1,0) && rejected(1,1));
    assert(!rejected(0,1) && !rejected(0,2) && calls==5);
    UINTN n;
    UINT8 *original=read_input(argv[1],&n);
    KERNEL k={0};
    DpaReport report;
    assert(ParseKernel(original,n,&k)==EFI_SUCCESS);
    assert(DpaProcess(original,n,k.Base,8ULL<<30,NULL,NULL,NULL,&report)==DPA_OK);
    /* Change only the in-memory file kind to isolate the format check. */
    UINT8 *test=malloc(n);
    assert(test && n>=32);
    memcpy(test,original,n);
    assert(U32(test+12)==2);
    test[12]=12;
    assert(ParseKernel(test,n,&k)==EFI_UNSUPPORTED);
    assert(DpaProcess(test,n,k.Base,8ULL<<30,NULL,NULL,NULL,&report)==DPA_IMAGE);
    free(original);
    free(test);
    puts("PASS native static cache required. Empty and error results rejected.");
    puts("PASS R9B accepted by both existing loader parsers, fileset kind refused.");
    return 0;
}
