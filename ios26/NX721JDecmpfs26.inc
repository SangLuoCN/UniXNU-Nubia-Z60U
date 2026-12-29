// R7. Read-only AppleFSCompression formats seen on the authenticated NX721J HFSX root.
// The kernel and host tests use the same codec, scatter logic and range checks.
#include "miscfs/apfs/libdeflate/libdeflate.h"
#include "miscfs/apfs/libzbitmap/libzbitmap.h"

#define NX7_UNIT 65536u
#define NX7_MAX_IN (NX7_UNIT+1u)

#ifndef NX7_HOST_TEST
static int nx7_allowed(vnode_t vp, vfs_context_t ctx)
{
    if (!vp || !ctx || ctx != decmpfs_ctx || vnode_vtype(vp) != VREG) return 0;
    mount_t mp = vnode_mount(vp);
    return mp && (vfs_flags(mp) & MNT_ROOTFS) && vfs_isrdonly(mp) &&
           !strcmp(vfs_statfs(mp)->f_fstypename, "hfs");
}

static int nx7_resource(vnode_t vp,vfs_context_t ctx,uint64_t at,void *buf,size_t n,size_t *len)
{
    size_t got = 0;
    if (!buf) return vn_getxattr(vp,XATTR_RESOURCEFORK_NAME,NULL,len,XATTR_NODEFAULT,ctx);
    UIO_STACKBUF(space,1);
    uio_t u=uio_createwithbuffer(1,(off_t)at,UIO_SYSSPACE,UIO_READ,space,sizeof(space));
    if (!u || uio_addiov(u,CAST_USER_ADDR_T(buf),n)) return EINVAL;
    int err=vn_getxattr(vp,XATTR_RESOURCEFORK_NAME,u,&got,XATTR_NODEFAULT,ctx);
    return err ? err : (uio_resid(u) ? EIO : 0);
}

static void *nx7_alloc(size_t n) {return kalloc_data(n,Z_WAITOK);}
static void nx7_free(void *p,size_t n) {if(p) kfree_data(p,n);}
#endif

struct nx7_layout {
    vnode_t vp;
    vfs_context_t ctx;
    uint64_t resource,logical;
    uint32_t type,count,base,limit;
};

static uint32_t nx7_le(const uint8_t *a)
{
    return (uint32_t)a[0] | ((uint32_t)a[1]<<8) | ((uint32_t)a[2]<<16) | ((uint32_t)a[3]<<24);
}
static uint32_t nx7_be(const uint8_t *a)
{
    return (uint32_t)a[3] | ((uint32_t)a[2]<<8) | ((uint32_t)a[1]<<16) | ((uint32_t)a[0]<<24);
}
static int nx7_read(struct nx7_layout *l,uint64_t at,void *dst,size_t n)
{
    if (!n || !dst || at>l->resource || n>l->resource-at) return EIO;
    return nx7_resource(l->vp,l->ctx,at,dst,n,NULL);
}
static int nx7_header(struct nx7_layout *l,vnode_t vp,vfs_context_t ctx,decmpfs_header *h)
{
    if (!h || h->compression_magic!=DECMPFS_MAGIC || h->attr_size<16 || !nx7_allowed(vp,ctx))
        return EINVAL;
    l->vp=vp; l->ctx=ctx; l->type=h->compression_type; l->logical=h->uncompressed_size;
    if (l->type==9) {
        if (l->logical>2048 || h->attr_size!=17u+l->logical || h->attr_bytes[0]!=0xcc)
            return EIO;
        return 0;
    }
    if ((l->type!=4 && l->type!=14) || h->attr_size!=16 || !l->logical ||
        l->logical>0x80000000ULL) return EINVAL;
    size_t bytes=0;
    int err=nx7_resource(vp,ctx,0,NULL,0,&bytes);
    if (err) return err;
    if (!bytes || bytes>UINT32_MAX) return EIO;
    l->resource=bytes;
    l->count=(uint32_t)((l->logical+NX7_UNIT-1)/NX7_UNIT);
    uint8_t meta[16];
    if (l->type==14) {
        l->base=0; l->limit=(uint32_t)bytes;
        if ((err=nx7_read(l,0,meta,4))) return err;
        if (nx7_le(meta)!=4*(l->count+1)) return EIO;
        if ((err=nx7_read(l,4*l->count,meta,4))) return err;
        return nx7_le(meta)==l->limit ? 0 : EIO;
    }
    if ((err=nx7_read(l,0,meta,16))) return err;
    uint32_t data=nx7_be(meta), map=nx7_be(meta+4);
    uint32_t size=nx7_be(meta+8), maplen=nx7_be(meta+12);
    if (data<16 || (uint64_t)data+size!=map || (uint64_t)map+maplen!=bytes ||
        size<8u+8u*l->count) return EIO;
    if ((err=nx7_read(l,data,meta,8))) return err;
    if (nx7_be(meta)!=size-4 || nx7_le(meta+4)!=l->count) return EIO;
    l->base=data+4;
    l->limit=size-4;
    return 0;
}

// Read just the selected table entries. No file-sized allocations, even in pagein.
static int nx7_entry(struct nx7_layout *l,uint32_t i,uint64_t *at,uint32_t *n)
{
    uint8_t pair[16];
    if (i>=l->count) return EIO;
    uint32_t a,z;
    int err;
    if (l->type==14) {
        if ((err=nx7_read(l,4u*i,pair,8))) return err;
        a=nx7_le(pair);z=nx7_le(pair+4);
        if (a<4*(l->count+1)) return EIO;
    } else {
        uint64_t p=(uint64_t)l->base+4+8u*i;
        if ((err=nx7_read(l,p-(i?8:0),pair,i?16:8))) return err;
        const uint8_t *e=pair+(i?8:0);
        a=nx7_le(e);
        const uint32_t table=4u+8u*l->count;
        if (a<table || (i?(uint64_t)nx7_le(pair)+nx7_le(pair+4)!=a:a!=table) ||
            nx7_le(e+4)>UINT32_MAX-a) return EIO;
        z=a+nx7_le(e+4);
    }
    if (z<=a || z>l->limit || z-a>NX7_MAX_IN || (i+1==l->count && z!=l->limit)) return EIO;
    *at=(uint64_t)l->base+a;
    *n=z-a;
    return 0;
}
static int nx7_check(vnode_t vp,vfs_context_t ctx,decmpfs_header *h)
{
    struct nx7_layout layout={0};
    return nx7_header(&layout,vp,ctx,h);
}
static int nx7_decode(unsigned type,struct libdeflate_decompressor *inflater,
                      const uint8_t *src,size_t n,uint8_t *dst,size_t expected)
{
    size_t got=0,used=0;
    if (!n || !expected || expected>NX7_UNIT) return EIO;
    if (src[0]==0xff) {
        if (n!=expected+1) return EIO;
        memcpy(dst,src+1,expected);
        return 0;
    }
    if (type==4) {
        // Some 23G90 resource entries reserve more bytes than the zlib stream.
        // The stream checksum and exact output length are mandatory. Never
        // use the suffix as data or carry it into the following piece.
        if (!inflater || libdeflate_zlib_decompress_ex(inflater,src,n,dst,expected,&used,&got)
                !=LIBDEFLATE_SUCCESS || !used || used>n || got!=expected) return EIO;
        return 0;
    }
    if (type!=14 || n<4 || memcmp(src,"ZBM\x09",4) ||
            zbm_decompress(dst,expected,src,n,&got) || got!=expected) return EIO;
    return 0;
}
static int nx7_fetch(vnode_t vp,vfs_context_t ctx,decmpfs_header *h,off_t offset,
                     user_ssize_t size,int nvec,decmpfs_vector *v,uint64_t *read)
{
    if (!read) return EINVAL;
    *read=0;
    if (offset<0 || size<0 || nvec<0 || (!v && size)) return EINVAL;
    struct nx7_layout l={0};
    int err=nx7_header(&l,vp,ctx,h);
    if (err) return err;
    uint64_t pos=(uint64_t)offset;
    if (!size || pos>=l.logical) return 0;
    uint64_t len=(uint64_t)size;
    if (len>l.logical-pos) len=l.logical-pos;
    uint64_t left=len;
    for (int j=0;j<nvec && left;j++) {
        if (v[j].size<0 || (!v[j].buf && v[j].size)) return EINVAL;
        left -= (uint64_t)v[j].size<left?(uint64_t)v[j].size:left;
    }
    if (left) return EINVAL;
    struct libdeflate_decompressor *inflater=NULL;
    uint8_t *in=NULL,*block=NULL;
    if (l.type!=9) {
        in=nx7_alloc(NX7_MAX_IN);block=nx7_alloc(NX7_UNIT);
        if (l.type==4) inflater=libdeflate_alloc_decompressor();
        if (!in || !block || (l.type==4 && !inflater)) {err=ENOMEM;goto done;}
    }
    int vec=0;
    uint64_t displacement=0;
    left=len;
    while (left) {
        uint32_t index=(uint32_t)(pos/NX7_UNIT);
        uint64_t at=0;
        uint32_t encoded=0;
        size_t skip=pos%NX7_UNIT;
        size_t want=l.logical-(uint64_t)index*NX7_UNIT;
        if (want>NX7_UNIT) want=NX7_UNIT;
        const uint8_t *bytes;
        if (l.type==9) {
            bytes=h->attr_bytes+1;
        } else {
            err=nx7_entry(&l,index,&at,&encoded);
            if (!err) err=nx7_read(&l,at,in,encoded);
            if (!err) err=nx7_decode(l.type,inflater,in,encoded,block,want);
            if (err) goto done;
            bytes=block;
        }
        size_t run=want-skip;
        if (run>left) run=(size_t)left;
        while (run) {
            while (vec<nvec && displacement==(uint64_t)v[vec].size) {vec++;displacement=0;}
            if (vec>=nvec) {err=EINVAL;goto done;}
            size_t take=(size_t)((uint64_t)v[vec].size-displacement);
            if (take>run) take=run;
            memcpy((uint8_t *)v[vec].buf+displacement,bytes+skip,take);
            displacement+=take;run-=take;skip+=take;pos+=take;left-=take;
        }
    }
    *read=len;
done:
    if (inflater) libdeflate_free_decompressor(inflater);
    nx7_free(block,NX7_UNIT);
    nx7_free(in,NX7_MAX_IN);
    return err;
}
