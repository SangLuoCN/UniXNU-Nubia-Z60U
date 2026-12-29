#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <assert.h>
typedef uint64_t UINT64;
typedef size_t UINTN;
typedef uint32_t UINT32;
typedef uint8_t UINT8;
typedef int BOOLEAN, EFI_STATUS;
typedef void VOID;
typedef char CHAR8;
#define STATIC static
#define CONST const
#define TRUE 1
#define FALSE 0
#define MAX_UINTN SIZE_MAX
#define MAX_UINT64 UINT64_MAX
#define MAX_SEGMENTS 64
#define WINDOW_SIZE (256ULL<<20)
#define SIZE_16KB 16384ULL
#define SIZE_2MB (2ULL<<20)
#define SIZE_32MB (32ULL<<20)
#define EFI_SUCCESS 0
#define EFI_UNSUPPORTED 3
#define EFI_LOAD_ERROR 1
#define MIN(x,y) ((x)<(y)?(x):(y))
#define MAX(x,y) ((x)>(y)?(x):(y))
#define ZeroMem(p,n) memset(p,0,n)
#define CompareMem memcmp
#define AsciiStrCmp strcmp
#define ScanMem8(p,n,v) memchr(p,v,n)
#define ALIGN_VALUE(x,n) (((x)+(n)-1)&~((UINTN)(n)-1))
#define ZORN_SCANOUT_PROPERTY "zorn,scanout-reservation"
#define ZORN_SCANOUT_WORDS 8
static UINT32 ReadUnaligned32(const VOID *p){ UINT32 t; memcpy(&t,p,4); return t; }
static UINT64 ReadUnaligned64(const VOID *p){ UINT64 t; memcpy(&t,p,8); return t; }
static int IsZeroBuffer(const UINT8 *p, UINTN n){while(n--) if (*p++)return 0; return 1;}
#ifdef NX_R11
#define CopyMem memcpy
#include "DarwinPacEntropy.h"
#endif
#include "WindowSize.h"
#include "DarwinBootImage.h"
/* Run the pinned loader parsers on the exact inputs before FAT packaging. */
static UINT8 *read_input(const char *name, UINTN *length) {
    FILE *f = fopen(name, "rb");
    if (!f || fseek(f,0,SEEK_END)) exit(64);
    long n = ftell(f);
    if (n <= 0 || n > (128L<<20)) exit(65);
    rewind(f);
    UINT8 *data = malloc(n);
    if (!data || fread(data,1,n,f)!=(UINTN)n) exit(66);
    fclose(f);
    *length=n;
    return data;
}
/* The release case also checks the exact kernel bytes. */
int main(int argc,char **argv) {
    if(argc!=3 && argc!=4) return 64;
    UINTN len,sz,o=0,rd=SIZE_MAX,t=SIZE_MAX,b=SIZE_MAX,s=SIZE_MAX,e=SIZE_MAX,a=SIZE_MAX,c=SIZE_MAX;
    UINT8 *adt=read_input(argv[1],&len), *tc=read_input(argv[2],&sz);
    UINT64 w=0;
    BOOLEAN packed=FALSE;
    if(!AdtNode(adt,len,&o,0,3,&rd,&t,&w,&packed,&b,&s,&e,&a,&c) ||
       o!=len || b==SIZE_MAX || s==SIZE_MAX || e==SIZE_MAX || w!=(8ULL<<30) ||
       packed || rd!=SIZE_MAX || c!=SIZE_MAX) return 2;
    if(t==SIZE_MAX || t+16>len || !IsZeroBuffer(adt+t,16) || !ValidTrustCaches(tc,sz)) return 3;
    if(argc==4) {
        KERNEL k={0};
        UINTN n=0;
        UINT8 *kernel=read_input(argv[3],&n);
        if(ParseKernel(kernel,n,&k)!=EFI_SUCCESS || k.End<=k.Base ||
           k.End-k.Base+len+sz+(5<<14)>w) return 4;
        printf("PASS DarwinBoot26 kernel, %zu segments, requested memory %llu bytes\n",k.Count,(unsigned long long)w);
        free(kernel);
    }
    free(tc); free(adt);
    puts("PASS DarwinBoot26 ADT and TrustCache parsers");
    return 0;
}
