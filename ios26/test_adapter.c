/* Isolated test doubles, built for ARM64. No physical MMIO or device required. */
#include <stdint.h>
#include <stddef.h>
typedef unsigned int DTEntry;
typedef uintptr_t vm_offset_t;
enum { kSuccess = 0, VM_WIMG_IO = 7, VM_PROT_READ = 1 };
static int enable, page_size, invalid, mapped, unmapped;
#define PAGE_SIZE page_size
static uint32_t host[4096] __attribute__((aligned(16384)));
static uint64_t ranges[3] = {0, 0x01000000, 0x18000000};
static uint64_t reg[10] = {0x00d84000, 0x3000};
static int eq(const char *a, const char *b)
{
    while (*a && *a == *b) { ++a; ++b; }
    return *a == *b;
}
static int SecureDTLookupEntry(DTEntry base, const char *name, DTEntry *out)
{
    if (base) return -1;
    *out = eq(name,"/product") ? 1 : eq(name,"/arm-io") ? 2 :
        eq(name,"/arm-io/ufshc") ? 3 : 0;
    return *out ? 0 : -1;
}
static int SecureDTGetProperty(DTEntry dt, const char *name, const void **p, unsigned *sz)
{
    if (dt==1 && eq(name,"model")) { *p=invalid==1 ? "zte,other!" : "zte,nx721j"; *sz=11; }
    else if (dt==2 && eq(name,"ranges")) { *p=ranges; *sz=sizeof(ranges); }
    else if (dt==3 && eq(name,"reg")) { *p=reg; *sz=invalid==2 ? 16 : sizeof(reg); }
    else if (dt==3 && eq(name,"compatible")) { *p="qcom,ufshc"; *sz=11; }
    else if (dt==3 && eq(name,"status")) { *p="ok"; *sz=3; }
    else return -1;
    return 0;
}
static int PE_parse_boot_argn(const char *arg, int *v, unsigned size)
{
    *v = enable;
    return size==sizeof(*v) && eq(arg,"nx721j-ufs-survey");
}
static vm_offset_t io_map(uint64_t pa, unsigned size, int mem, int prot, int temporary)
{
    ++mapped;
    return pa==0x1d84000 && size==0x3000 && mem==VM_WIMG_IO && prot==VM_PROT_READ &&
        temporary && invalid!=3 ? (uintptr_t)host : 0;
}
static void ml_io_unmap(vm_offset_t addr, unsigned sz)
{
    unmapped += addr==(uintptr_t)host && sz==16384 ? 1 : 100;
}
#include "nx721j_ufs.h"
#define CHECK(expr) do { if (!(expr)) return __LINE__; } while (0)
int main(void)
{
    page_size=16384;
    host[0]=0x1f; host[2]=0x300; host[12]=1; host[13]=1;
    nx721j_ufs_handoff();
    enable=1; page_size=4096; nx721j_ufs_handoff();
    page_size=16384; invalid=1; nx721j_ufs_handoff();
    invalid=2; nx721j_ufs_handoff();
    invalid=0; ++reg[0]; nx721j_ufs_handoff(); --reg[0];
    ranges[2]=0x1000; nx721j_ufs_handoff(); ranges[2]=0x18000000;
    CHECK(mapped==0 && unmapped==0 && nx721j_ufs_result==-1);
    invalid=3; nx721j_ufs_handoff();
    CHECK(mapped==1 && unmapped==0 && nx721j_ufs_result==NX_UNAVAILABLE);
    invalid=0; nx721j_ufs_handoff();
    CHECK(mapped==2 && unmapped==1 && nx721j_ufs_result==NX_PRESENT);
    CHECK(nx721j_ufs_snapshot.words[NX_CAP2]==host[0]);
    host[22]=1; nx721j_ufs_handoff();
    CHECK(nx721j_ufs_result==NX_BUSY);
    host[22]=0; host[12]=0; nx721j_ufs_handoff();
    CHECK(nx721j_ufs_result==NX_NO_DEVICE);
    host[13]=0; nx721j_ufs_handoff();
    CHECK(nx721j_ufs_result==NX_DISABLED && mapped==5 && unmapped==4);
    return 0;
}
