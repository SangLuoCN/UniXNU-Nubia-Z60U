// SPDX-License-Identifier: BSD-2-Clause-Patent
// Host test of the actual Stage 1 policy. Only GCD, MMU and firmware HOB services are modeled.
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <libfdt.h>
#include "Nx721jMailbox.h"
#define NX_HOST_TEST
#define STATIC static
#define CONST const
#define VOID void
typedef uint8_t UINT8;
typedef uint64_t UINT64,UINTN;
typedef intptr_t INTN;
typedef int32_t INT32;
typedef char CHAR8;
typedef int BOOLEAN,EFI_STATUS;
#define MAX_UINT64 UINT64_MAX
#define CompareMem memcmp
#define AsciiStrCmp strcmp
#define FdtGetProp fdt_getprop
#define FdtGetName fdt_get_name
#define FdtPathOffset fdt_path_offset
#define FdtFirstSubnode fdt_first_subnode
#define FdtNextSubnode fdt_next_subnode
#define FdtGetNumberOfReserveMapEntries fdt_num_mem_rsv
#define FdtGetReserveMapEntry fdt_get_mem_rsv
#define EFI_ERROR(x) ((x)!=0)
enum {FALSE=0, TRUE=1, EfiGcdMemoryTypeNonExistent=0, EfiGcdMemoryTypeSystemMemory=2,
      EFI_MEMORY_UC=1,EFI_MEMORY_WC=2,EFI_MEMORY_WT=4,EFI_MEMORY_WB=8,
      EFI_SUCCESS=0,EFI_ACCESS_DENIED=15,EFI_DEVICE_ERROR=7};
typedef struct {
    UINT64 BaseAddress,Length,Attributes;
    unsigned GcdMemoryType;
} EFI_GCD_MEMORY_SPACE_DESCRIPTOR;
static EFI_GCD_MEMORY_SPACE_DESCRIPTOR space;
static int step,fail;
static UINT64 mapped,length;
static int fault(int next) {
    assert(++step==next);
    return fail==next ? EFI_DEVICE_ERROR:0;
}
static int inspect(UINT64 base, EFI_GCD_MEMORY_SPACE_DESCRIPTOR *d){
    assert(base==0x8C0000000ULL);
    *d=space;
    return fault(step==0?1:5);
}
static int ArmSetMemoryAttributes(UINT64 base,UINT64 n,UINT64 attrs,UINT64 mask){
    mapped=base; length=n;
    assert(mapped==0x8C0000000ULL && length==0x220000000ULL && attrs==EFI_MEMORY_WB && mask==0);
    return fault(2);
}
static int add(unsigned type,UINT64 base,UINT64 n,UINT64 cap){
    assert(type==EfiGcdMemoryTypeSystemMemory && base==mapped && n==length && (cap&EFI_MEMORY_WB));
    int rc=fault(3);
    if(!rc)space=(EFI_GCD_MEMORY_SPACE_DESCRIPTOR){base,n,0,type};
    return rc;
}
static int set(UINT64 base,UINT64 n,UINT64 attr){
    assert(base==mapped && n==length && attr==EFI_MEMORY_WB);
    int rc=fault(4);
    if(!rc)space.Attributes=attr;
    return rc;
}
static struct {
    int (*GetMemorySpaceDescriptor)(UINT64,EFI_GCD_MEMORY_SPACE_DESCRIPTOR *);
    int (*AddMemorySpace)(unsigned,UINT64,UINT64,UINT64);
    int (*SetMemorySpaceAttributes)(UINT64,UINT64,UINT64);
} svc={inspect,add,set},*gDS=&svc;
#include "NxHighRam26.c"

static unsigned char raw[0x200000] __attribute__((aligned(8)));
static unsigned char copy[0x200000] __attribute__((aligned(8)));
static size_t size;
static void *fresh(void){
    assert(fdt_open_into(raw,copy,sizeof(copy))==0);
    return copy;
}
static void reject(void){
    assert(!NxTreeAllows(copy,sizeof(copy)));
}
static int node(const char *p){int n=fdt_path_offset(copy,p);assert(n>=0);return n;}
int main(int argc,char **argv){
    assert(argc==2);
    FILE *f=fopen(argv[1],"rb");
    assert(f);
    size=fread(raw,1,sizeof(raw),f);assert(feof(f));fclose(f);
    assert(NxTreeLocation(0xb500c000,size,0xa8311000,192ULL<<20));
    assert(!NxTreeLocation(0xb500c001,size,0xa8311000,192ULL<<20));
    assert(!NxTreeLocation(0xb7fff000,size,0xa8311000,192ULL<<20));
    assert(!NxTreeLocation(0xa9000000,size,0xa8311000,192ULL<<20));
    assert(!NxTreeLocation(0,40,0xa8311000,192ULL<<20));
    assert(NxTreeAllows(raw,size));
    assert(!NxTreeAllows(raw,size-1));
    assert(!NxTreeAllows(raw,32));
    puts("PASS live NX721J FDT, reversed adjacent banks, FDT bounds and FAT/shim overlap checks");
    fresh();
    assert(fdt_del_node(copy,node("/memory"))==0);reject();
    fresh();assert(!fdt_setprop_string(copy,node("/memory"),"status","disabled"));reject();
    fresh();assert(!fdt_setprop_u32(copy,0,"#address-cells",1));reject();
    fresh();assert(!fdt_setprop_u32(copy,0,"qcom,msm-id",0));reject();
    fresh();assert(!fdt_del_node(copy,node("/reserved-memory")));reject();
    fresh();assert(!fdt_add_mem_rsv(copy,NX_LOW-4096,8192));reject();
    fresh();assert(!fdt_add_mem_rsv(copy,NX_END-4096,4096));reject();
    fresh();assert(!fdt_add_mem_rsv(copy,NX_END,4096));assert(NxTreeAllows(copy,sizeof(copy)));
    fresh();assert(!fdt_setprop_u64(copy,node("/chosen"),"linux,initrd-start",NX_LOW));
    assert(!fdt_setprop_u64(copy,node("/chosen"),"linux,initrd-end",NX_LOW+4096));reject();
    fdt64_t busy[]={cpu_to_fdt64(NX_LOW+4096),cpu_to_fdt64(4096)};
    fresh();assert(!fdt_setprop(copy,node("/reserved-memory/splash_region"),"reg",busy,sizeof(busy)));reject();
    fresh();assert(!fdt_setprop_u64(copy,node("/reserved-memory/debug_kinfo_region"),"size",8192));reject();
    fdt64_t reg[]={cpu_to_fdt64(NX_LOW),cpu_to_fdt64(0x140000000ULL),
                   cpu_to_fdt64(0xA00001000ULL),cpu_to_fdt64(0x200000000ULL)};
    fresh();assert(!fdt_setprop(copy,node("/memory"),"reg",reg,sizeof(reg)));reject();
    fresh();assert(!fdt_setprop(copy,node("/memory"),"reg",reg,sizeof(reg)-1));reject();
    reg[2]=cpu_to_fdt64(UINT64_MAX-1);
    fresh();assert(!fdt_setprop(copy,node("/memory"),"reg",reg,sizeof(reg)));reject();
    reg[2]=cpu_to_fdt64(0xA00000000ULL);
    fresh();assert(!fdt_setprop(copy,node("/memory"),"reg",reg,sizeof(reg)));
    assert(NxTreeAllows(copy,sizeof(copy)));
    puts("PASS missing/disabled bank, malformed cells, 4K gap, overflow, reserved-memory, reserve map and initrd exclusions");
    UINTN stage=0;
    for(int n=1;n<=5;n++){
        step=0; fail=n;
        space=(EFI_GCD_MEMORY_SPACE_DESCRIPTOR){NX_LOW,NX_LEN,0,0};
        assert(NxPublishRam(&stage)!=EFI_SUCCESS && step==n);
    }
    step=fail=0;space=(EFI_GCD_MEMORY_SPACE_DESCRIPTOR){NX_LOW,NX_LEN-4096,0,0};
    assert(NxPublishRam(&stage)==EFI_ACCESS_DENIED && step==1);
    step=0;space=(EFI_GCD_MEMORY_SPACE_DESCRIPTOR){NX_LOW,NX_LEN,0,1};
    assert(NxPublishRam(&stage)==EFI_ACCESS_DENIED && step==1);
    step=0;space=(EFI_GCD_MEMORY_SPACE_DESCRIPTOR){0x100000000ULL,0xf00000000ULL,0,0};
    assert(NxPublishRam(&stage)==EFI_SUCCESS && step==5 && stage==15);
    printf("PASS ordered GCD and MMU mock, all five failure injections and occupied/short GCD. base=%#llx length=%#llx\n",(unsigned long long)mapped,(unsigned long long)length);
}
