#include "NX721JMetalPolicy26.h"
#include <assert.h>
#include <errno.h>
#include <stdio.h>
int main(void) {
    assert(nx26_metal_mount_route(0,ENOENT)==0);
    assert(nx26_metal_mount_route(ENOENT,ENOENT)==1);
    int failures[]={EACCES,EIO,ELOOP,ENOTDIR,ENOMEM,ENAMETOOLONG};
    for(unsigned i=0;i<sizeof(failures)/sizeof(failures[0]);++i)
        assert(nx26_metal_mount_route(failures[i],ENOENT)==-1);
    assert(!nx26_metal_needs_turnip(0));
    assert(nx26_metal_needs_turnip(1) && nx26_metal_needs_turnip(~0ul));
    puts("PASS existing/absent mount target; permission/I/O/loop/type errors refused; Route3 and legacy Turnip selection");
}
