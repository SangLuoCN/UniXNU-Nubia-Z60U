// Test the exact R6 lower-source resolver with a small reference-counted VFS model.
#include <assert.h>
#include <stdint.h>
#include <string.h>
#include <errno.h>
#include <stdio.h>
typedef struct {int mount,dir,refs;} *vnode_t;
typedef int vfs_context_t;
#define NULLVP NULL
#define VDIR 1
#define VNODE_LOOKUP_NOFOLLOW 1
#define VNODE_LOOKUP_NOCROSSMOUNT 2
#define VNODE_LOOKUP_NOFOLLOW_ANY 4
#include "nx6_bundles.h"
enum { ZORN_STAGING_BUNDLE_COUNT=sizeof(zorn26StagedBundles)/sizeof(*zorn26StagedBundles) };
static vnode_t root,data,lower,src,app;
static int fault,missing,indexSeen;
static void nx6_emit(unsigned code,int err,uint64_t n,uint64_t detail) {
    if(code==0x111) {assert(err && n<50); indexSeen=(int)n;}
    if(code==0x110 && !err)assert(n==((1ULL<<50)-1) && detail==50);
}
static int vnode_vtype(vnode_t n){return n->dir;}
static void vnode_put(vnode_t n){assert(n && n->refs>0);n->refs--;}
static int vnode_mount(vnode_t n){return n->mount;}
static int vnode_isvroot(vnode_t n){return fault!=1 && n==data;}
static int zorn26_writable_data_mount(int m){return fault!=2 && m==2;}
static int vfs_isrdonly(int m){return fault!=3 && m==1;}
static vnode_t hold(vnode_t n){n->refs++;return n;}
static vnode_t vfs_rootvnode(void){return fault==4?NULL:hold(root);}
static vnode_t vfs_vnodecovered(int m){assert(m==2);return fault==5?NULL:hold(lower);}
static int vnode_lookupat(const char *s,int flags,vnode_t *out,int ctx,vnode_t parent){
    assert(flags==7 && !ctx);
    if(parent==lower){assert(!strcmp(s,"staged_system_apps"));if(fault==6)return ENOENT;*out=hold(src);}
    else{
        assert(parent==src);
        if(missing>=0 && !strcmp(s,zorn26StagedBundles[missing]))return ENOENT;
        *out=hold(app);
    }
    return 0;
}
#include "NX721JStageSource26.inc"
static void test(int f,int absent){
    fault=f;missing=absent;indexSeen=-1;
    lower->mount=f==7?2:1;src->mount=f==8?2:1;app->mount=f==9?2:1;
    lower->dir=f!=10;src->dir=f!=11;app->dir=f!=12;
    vnode_t output=NULL;
    int rc=nx6_stage_source(data,&output,0);
    if(!f && absent<0){assert(!rc && output==src && output->refs==1);vnode_put(output);}
    else{assert(rc && !output);if(absent>=0)assert(rc==ENOENT && indexSeen==absent);}
    assert(!root->refs && !lower->refs && !src->refs && !app->refs && !data->refs);
}
int main(void){
    assert(ZORN_STAGING_BUNDLE_COUNT==50);
    __typeof__(*root) nodes[5]={{1,1,0},{2,1,0},{1,1,0},{1,1,0},{1,1,0}};
    root=nodes;data=nodes+1;lower=nodes+2;src=nodes+3;app=nodes+4;
    for(int f=0;f<=12;f++)test(f,-1);
    for(int n=0;n<50;n++)test(0,n);
    puts("PASS R6 original lower-root selection, 50 missing apps, 12 invalid source or mount states, balanced vnode references");
}
