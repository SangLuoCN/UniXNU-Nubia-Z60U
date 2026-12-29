/* NX721J arm64e prelinked kernel collections. Shared by the image parser
 * and the hardware-authenticated fixup pass. No allocation or file writes.
 * This accepts the native XnuPrelink dialect, not arbitrary restore images. */
#ifndef NX721J_FILESET26_H
#define NX721J_FILESET26_H
typedef unsigned char NxByte;
typedef unsigned int NxU32;
typedef unsigned long long NxU64;
typedef struct {
    NxU64 va, span, off, bytes;
    NxU32 prot;
} NxRegion;
typedef struct {
    NxU64 root, entry, kernel, keys, config, configVa;
    NxU32 fixups, length, segments, members;
} NxCollection;

static NxU32 Nx32(const NxByte *p) {
    return (NxU32)p[0] | (NxU32)p[1]<<8 | (NxU32)p[2]<<16 | (NxU32)p[3]<<24;
}
static NxU64 Nx64(const NxByte *p) { return Nx32(p) | ((NxU64)Nx32(p+4)<<32); }
static int NxRange(NxU64 at, NxU64 n, NxU64 end) { return at<=end && n<=end-at; }
static int NxEq(const NxByte *p, const char *s, NxU32 limit) {
    for (NxU32 i=0;i<limit;i++) {
        if (p[i]!=(NxByte)s[i]) return 0;
        if (!p[i]) return 1;
    }
    return 0;
}
static int NxHeader(const NxByte *file, NxU64 size, NxU64 at, NxU32 type, NxU64 *end) {
    if (!NxRange(at,32,size)) return 0;
    const NxByte *p=file+at;
    NxU32 count=Nx32(p+16), commands=Nx32(p+20);
    if (Nx32(p)!=0xfeedfacfU || Nx32(p+4)!=0x100000cU ||
        (Nx32(p+8)&0xffffffU)!=2 || Nx32(p+12)!=type || !count ||
        count>commands/8 || count>4096 || !NxRange(at+32,commands,size)) return 0;
    *end=at+32+commands;
    return 1;
}
static int NxThread(const NxByte *p, NxU32 n, NxU64 *entry) {
    if (*entry || n!=288 || Nx32(p+8)!=6 || Nx32(p+12)!=68) return 0;
    *entry=Nx64(p+272);
    return *entry && !(*entry&3);
}
static int NxSegment(const NxByte *p, NxU32 n, NxU64 size, NxRegion *v) {
    if (n<72 || Nx32(p+64)>(n-72)/80 || (n-72)%80) return 0;
    v->va=Nx64(p+24); v->span=Nx64(p+32); v->off=Nx64(p+40); v->bytes=Nx64(p+48);
    NxU32 max=Nx32(p+56);
    v->prot=Nx32(p+60);
    return v->bytes<=v->span && NxRange(v->va,v->span,~0ULL) &&
        NxRange(v->off,v->bytes,size) && !(v->prot & ~max) && !(max&~7U) && (max&6U)!=6;
}
static int NxContains(const NxRegion *v,NxU64 va,NxU64 off,NxU64 len) {
    return va>=v->va && off>=v->off && va-v->va==off-v->off &&
        NxRange(off-v->off,len,v->bytes);
}
static int NxMember(const NxByte *file,NxU64 size,const NxByte *cmd,
                    const NxRegion *roots,NxCollection *c) {
    NxU64 va=Nx64(cmd+8), offset=Nx64(cmd+16), end=0, pc=0;
    NxU32 id=Nx32(cmd+24), n=Nx32(cmd+4), header=0, code=0;
    int kernel=NxEq(cmd+id,"com.apple.kernel",n-id);
    if ((offset&3) || !NxHeader(file,size,offset,kernel?2U:11U,&end)) return 0;
    if (kernel) {
        if (c->kernel) return 0;
        c->kernel=offset;
    }
    NxU64 at=offset+32;
    for (NxU32 i=0;i<Nx32(file+offset+16);++i) {
        if (!NxRange(at,8,end)) return 0;
        const NxByte *p=file+at;
        NxU32 op=Nx32(p), len=Nx32(p+4);
        if (len<8 || (len&7) || !NxRange(at,len,end)) return 0;
        if (op==0x19) {
            NxRegion v;
            if (!NxSegment(p,len,size,&v)) return 0;
            if (v.span) {
                NxU32 mapped=0;
                for (NxU32 j=0;j<c->segments;j++) {
                    const NxRegion *r=roots+j;
                    if (v.va<r->va || !NxRange(v.va-r->va,v.span,r->span)) continue;
                    if ((v.prot & ~r->prot) || (v.bytes && !NxContains(r,v.va,v.off,v.bytes))) return 0;
                    ++mapped;
                }
                if (mapped!=1) return 0;
            }
            if (NxEq(p+8,"__TEXT",16)) {
                if (++header!=1 || v.va!=va || v.off!=offset || v.bytes<end-offset || v.prot!=1) return 0;
            }
            if (kernel && (v.prot&4) && c->entry>=v.va && c->entry-v.va<v.bytes) ++code;
            for (NxU32 j=0;j<Nx32(p+64);++j) {
                const NxByte *sc=p+72+j*80;
                int keys=NxEq(sc,"__pac_keys",16), config=NxEq(sc,"__pac_config",16);
                NxU64 loc=Nx64(sc+32), bytes=Nx64(sc+40), pos=Nx32(sc+48);
                if (!keys && !config) continue;
                if (!kernel || !NxEq(sc+16,"__DATA",16) || !NxEq(p+8,"__DATA",16) ||
                    v.prot!=3 || (loc&7) || !NxContains(&v,loc,pos,bytes)) return 0;
                if (keys) {
                    if (c->keys || bytes!=80) return 0;
                    c->keys=loc;
                } else {
                    if (c->config || bytes!=32) return 0;
                    c->config=pos; c->configVa=loc;
                }
            }
        } else if (op==5) {
            if (!kernel || !NxThread(p,len,&pc)) return 0;
        } else if (op==0x80000034U || op==0x80000035U) return 0;
        at+=len;
    }
    return at==end && header==1 && (!kernel || (pc==c->entry && code==1));
}
static int NxInspect(const NxByte *file,NxU64 size,NxCollection *out) {
    NxRegion regions[64];
    NxCollection c={0};
    NxU64 at=32, end;
    NxU32 members[512];
    if (!file || !out || size>0xffffffffU || !NxHeader(file,size,0,12,&end)) return 0;
    for (NxU32 i=0;i<Nx32(file+16);i++) {
        if (!NxRange(at,8,end)) return 0;
        const NxByte *p=file+at;
        NxU32 op=Nx32(p), len=Nx32(p+4);
        if (len<8 || (len&7) || !NxRange(at,len,end)) return 0;
        if (op==0x19) {
            if (c.segments==64) return 0;
            NxRegion *v=regions+c.segments;
            if (!NxSegment(p,len,size,v) || !v->span || ((v->span | v->va | v->off)&0x3fff)) return 0;
            if (!c.segments) {
                if (!NxEq(p+8,"__TEXT",16) || v->off || v->bytes<end || !v->va || v->prot!=1) return 0;
                c.root=v->va;
            } else if (NxEq(p+8,"__TEXT",16) || v->va<c.root || v->va-c.root!=v->off) return 0;
            for (NxU32 j=0;j<c.segments;j++)
                if (regions[j].va<v->va+v->span && v->va<regions[j].va+regions[j].span) return 0;
            for (NxU32 j=0;j<Nx32(p+64);j++)
                if (NxEq(p+72+j*80,"__pac_keys",16) || NxEq(p+72+j*80,"__pac_config",16)) return 0;
            c.segments++;
        } else if (op==5) {
            if (!NxThread(p,len,&c.entry)) return 0;
        } else if (op==0x80000034U) {
            if (len!=16 || c.fixups) return 0;
            c.fixups=Nx32(p+8); c.length=Nx32(p+12);
            if (c.fixups<end || c.length<28 || !NxRange(c.fixups,c.length,size)) return 0;
        } else if (op==0x80000035U) {
            if (len<40 || c.members==512 || Nx32(p+28)!=0) return 0;
            NxU32 id=Nx32(p+24),j=id;
            if (id<32 || id>=len || !p[id] || Nx64(p+16)<end) return 0;
            while (j<len && p[j]) ++j;
            if (j==len || j-id>255) return 0;
            for (j=0;j<c.members;j++) {
                const NxByte *old=file+members[j];
                if (Nx64(old+8)==Nx64(p+8) || Nx64(old+16)==Nx64(p+16) ||
                    NxEq(old+Nx32(old+24),(const char *)p+id,Nx32(old+4)-Nx32(old+24))) return 0;
            }
            members[c.members++]=(NxU32)at;
        }
        at+=len;
    }
    if (at!=end || !c.entry || !c.root || !c.fixups || !c.members) return 0;
    NxU32 covered=0;
    for (NxU32 i=0;i<c.segments;i++) {
        const NxRegion *v=regions+i;
        if (c.fixups>=v->off && NxRange(c.fixups-v->off,c.length,v->bytes) && v->prot==1) covered++;
    }
    if (covered!=1) return 0;
    for (NxU32 i=0;i<c.members;i++)
        if (!NxMember(file,size,file+members[i],regions,&c)) return 0;
    if (!c.kernel || !c.keys || !c.config ||
        (c.keys<c.configVa+32 && c.configVa<c.keys+80)) return 0;
    *out=c;
    return 1;
}
#endif
