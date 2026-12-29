// Host adapter for NX721JDecmpfs26.inc, with the same XNU compression libraries.
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <errno.h>
#include <string.h>
#include <sys/types.h>
#include <assert.h>
#define NX7_HOST_TEST 1
#define DECMPFS_MAGIC 0x636d7066
typedef struct {const uint8_t *bytes;size_t length;} *vnode_t;
typedef int vfs_context_t;
typedef int64_t user_ssize_t;
typedef struct {void *buf;user_ssize_t size;} decmpfs_vector;
typedef struct __attribute__((packed)) {
    uint32_t attr_size,compression_magic,compression_type;
    uint64_t uncompressed_size;
    uint8_t attr_bytes[];
} decmpfs_header;
void *apfs_deflate_malloc(size_t n){return malloc(n);}
void apfs_deflate_free(void *p){free(p);}
static int nx7_allowed(vnode_t vp,vfs_context_t ctx){return vp && ctx;}
static int nx7_resource(vnode_t vp,vfs_context_t ctx,uint64_t at,void *dst,size_t n,size_t *len){
    if (!ctx) return EINVAL;
    if(!dst){*len=vp->length;return 0;}
    if(at>vp->length || n>vp->length-at)return EIO;
    memcpy(dst,vp->bytes+at,n);
    return 0;
}
static void *nx7_alloc(size_t n){return malloc(n);}
static void nx7_free(void *p,size_t n){(void)n;free(p);}
#include "NX721JDecmpfs26.inc"
int read_nx7(const void *attr,uint32_t len,const void *resource,size_t fork_len,off_t at,
             size_t amount,uint8_t *out,uint64_t *bytes){
    if(len<16 || len>8192 || amount>16*1024*1024 || (!resource && fork_len))return EINVAL;
    uint8_t local[8196];
    decmpfs_header *h=(void *)local;
    h->attr_size=len;
    memcpy(local+4,attr,len);
    __typeof__(*((vnode_t)NULL)) file={resource,fork_len};
    decmpfs_vector vec[4]={{out,amount/3},{NULL,0},{out+amount/3,amount/2},
        {out+amount/3+amount/2,amount-amount/3-amount/2}};
    int err=nx7_check(&file,1,h);
    return err?err:nx7_fetch(&file,1,h,at,amount,4,vec,bytes);
}
