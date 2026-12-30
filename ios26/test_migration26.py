"""Run the actual migration policy with same-build, first-install and IO failure fixtures."""
from pathlib import Path
import subprocess
import tempfile
import sys
import migration26

TEST = r'''
#include <assert.h>
#include "NX721JMigrationPolicy26.h"
static unsigned fault,writes,reads;static unsigned char dm[4096],mig[4096];
static size_t dm_size,mig_size;
static int read_file(void *cookie,const char *path,void *out,size_t cap,size_t *len) {
    (void)cookie;(void)cap;++reads;
    const void *p=NULL;size_t n=0;
    if(!strcmp(path,nx26TemplatePath)) {
        if(fault==1)return ENOENT;
        p=fault==2?"bad 23G90 Data v1\n":"K80 23G90 Data v1\n";n=18;
    } else if(!strcmp(path,nx26MiPath)) {
        if(fault==3)return ENOENT;
        p=fault==4?"bplist00otherbuild":fault==10?"<?xml build=23G90?>":"bplist00build23G90";n=18;
    } else if(!strcmp(path,nx26DmPath)){p=dm;n=dm_size;}
    else if(!strcmp(path,nx26MigPath)){p=mig;n=mig_size;}
    else assert(0);
    if(fault==8 && writes)return EIO;
    if(!n)return ENOENT;assert(n<=cap);memcpy(out,p,n);*len=n;return 0;
}
static int replace_file(void *cookie,const char *path,const void *p,size_t n) {
    (void)cookie;++writes;
    if(fault==6)return ENOSPC;
    if(fault==7)return 0;
    if(!strcmp(path,nx26DmPath)){memcpy(dm,p,n);dm_size=n;}
    else {assert(!strcmp(path,nx26MigPath));memcpy(mig,p,n);mig_size=n;}
    if(fault==9 && writes==2){mig[50]^=1;}
    return 0;
}
static uint64_t installed(void *cookie){(void)cookie;return fault==5?NX26_INSTALLED_APPS_MASK&~1: NX26_INSTALLED_APPS_MASK;}
static void fresh(unsigned f){fault=f;writes=reads=dm_size=mig_size=0;}
int main(void) {
    struct Nx26MigrationOps ops={NULL,read_file,replace_file,installed};
    fresh(0);assert(nx26_migration_apply(&ops)==0 && writes==2);
    assert(dm_size==138 && mig_size==295);
    assert(nx26_migration_apply(&ops)==0 && writes==2); /* already exact, no writes */
    mig[50]^=1;assert(nx26_migration_apply(&ops)==0 && writes==3); /* same-length damage */
    mig_size=156;assert(nx26_migration_apply(&ops)==0 && writes==4); /* observed incomplete file */
    for(unsigned f=1;f<=5;++f) {
        fresh(f);assert(nx26_migration_apply(&ops)==((f==1||f==3||f==5)?EAGAIN:EINVAL));assert(!writes);
    }
    fresh(10);assert(nx26_migration_apply(&ops)==0 && writes==2);
    fresh(6);assert(nx26_migration_apply(&ops)==ENOSPC && writes==1);
    fresh(7);assert(nx26_migration_apply(&ops)==ENOENT && writes==1);
    fresh(8);assert(nx26_migration_apply(&ops)==EIO && writes==1);
    fresh(9);assert(nx26_migration_apply(&ops)==EIO && writes==2);
    return 0;
}
'''

def test(base):
    migration26.check_reference(base/'references/UniXNU-zorn')
    with tempfile.TemporaryDirectory() as name:
        tmp=Path(name);src=tmp/'test.c';src.write_text(TEST)
        subprocess.run(['xcrun','clang','-std=c11','-Wall','-Wextra','-Werror',
                        '-fsanitize=address,undefined','-I',migration26.HERE,src,'-o',tmp/'test'],check=True)
        subprocess.run([tmp/'test'],check=True)
    print('PASS real migration policy: first-install retained, wrong build and missing app refused, '
          '156-byte and same-length corrupt preferences repaired, no duplicate writes, IO failures propagated')

if __name__=='__main__':test(Path(sys.argv[1]).resolve())
