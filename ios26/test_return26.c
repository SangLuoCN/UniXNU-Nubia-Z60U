// Host-only model of the pinned upstream return policy.
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
typedef int BOOLEAN,EFI_STATUS;
typedef int64_t INT64;
typedef uint64_t UINTN;
typedef char CHAR8;
#define CONST const
#define STATIC static
#define VOID void
#define TRUE 1
#define FALSE 0
#define AsciiStrCmp strcmp
enum { EFI_INVALID_PARAMETER=2, EFI_NOT_READY=6, EFI_DEVICE_ERROR=7, EfiResetCold=0 };
static unsigned draws,waits,resets;
static void pause_us(UINTN usec) {
    assert(draws==waits+1 && usec==1000000);
    waits++;
}
static void reset(unsigned kind, EFI_STATUS code, UINTN n, void *data) {
    assert(draws==8 && waits==8 && kind==EfiResetCold && code==EFI_NOT_READY && n==0 && data==NULL);
    resets++;
}
static void draw(void *context, EFI_STATUS status, UINTN seconds) {
    assert(context==&draws && status==EFI_NOT_READY && seconds==8-draws);
    draws++;
}
static struct { void (*Stall)(UINTN); } bs={pause_us},*gBS=&bs;
static struct { void (*ResetSystem)(unsigned,EFI_STATUS,UINTN,void*); } rt={reset},*gRT=&rt;
#include "ReturnPolicy.h"
int main(void) {
    BOOLEAN enabled;
    UINTN delay;
    assert(!UniXNUParseReturnPolicy("reset",0,&enabled,&delay));
    assert(!UniXNUParseReturnPolicy("reset",31,&enabled,&delay));
    assert(!UniXNUParseReturnPolicy("retry",8,&enabled,&delay));
    assert(UniXNUParseReturnPolicy("menu",8,&enabled,&delay) && !enabled);
    assert(UniXNUParseReturnPolicy("reset",8,&enabled,&delay) && enabled && delay==8);
    assert(UniXNUResetAfterReturn(delay,EFI_NOT_READY,draw,&draws)==EFI_DEVICE_ERROR);
    assert(resets==1 && draws==8 && waits==8);
    puts("PASS K80 return policy: 8 visible ticks, one cold reset requested, no automatic retry");
}
