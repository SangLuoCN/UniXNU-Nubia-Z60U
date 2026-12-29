/* Host ABI checks only. No device I/O and no signing keys. */
#define NX_R11
#define main old_inputs
#include "test_loader26.c"
#undef main
#include "DarwinPacFixups.h"

static BOOLEAN unavailable(VOID *ctx,UINT8 *value) { (void)ctx; (void)value; return FALSE; }
static unsigned long long count;
static int trial(UINT8 *p,UINTN size,int valid,int kind,unsigned auth,unsigned other) {
    KERNEL kernel={0}; DpaReport r={0};
    int loaded=ParseKernel(p,size,&kernel);
    int fixed=DpaProcess(p,size,0xfffffff006000000ULL,8ULL<<30,NULL,NULL,NULL,&r);
    if (valid) {
        if (loaded!=EFI_SUCCESS || fixed!=DPA_OK) {
            fprintf(stderr,"format %u parse %d validate %d\n",kind,loaded,fixed);
            return 0;
        }
        assert(r.Authenticated==auth && r.Rebased==other && r.KeysOffset && kernel.Count>0);
        assert(kernel.Base==0xfffffff006000000ULL && kernel.Entry>kernel.Base);
    } else if ((kind==0 && (loaded==EFI_SUCCESS || fixed==DPA_OK)) || (kind==1 && fixed==DPA_OK)) {
        fprintf(stderr,"invalid collection accepted, parse %d validate %d\n",loaded,fixed);
        return 0;
    }
    ++count;
    return 1;
}
static void mutate(UINT8 *p, UINTN size, UINTN at, UINT64 value, unsigned len, unsigned kind) {
    UINT8 saved[8];
    assert(at+len<=size && len && len<=8);
    memcpy(saved,p+at,len);
    memcpy(p+at,&value,len);
    assert(memcmp(saved,p+at,len));
    assert(trial(p,size,0,kind,0,0));
    memcpy(p+at,saved,len);
}
int main(int argc,char **argv) {
    assert(argc==6 && DarwinBootVerbose(" -v"));
    UINT8 keys[DARWIN_PAC_ENTROPY_BYTES];BOOLEAN used=FALSE;
    assert(!DarwinPacSelectEntropy(keys,unavailable,NULL,NULL,0,&used));
    UINTN n;
    unsigned auth=atoi(argv[3]),ordinary=atoi(argv[4]),members=atoi(argv[5]);
    assert(auth && ordinary && members);
    UINT8 *single=read_input(argv[1],&n);
    assert(trial(single,n,1,2,auth,ordinary));
    mutate(single,n,12,12,4,0);
    free(single);
    n=strtoull(argv[2],NULL,10);
    assert(n>16384 && n<(256ULL<<20));
    UINT8 *p=malloc(n);
    assert(p && fread(p,1,n,stdin)==n && fgetc(stdin)==EOF);
    assert(trial(p,n,1,12,auth,ordinary));
    NxCollection fs={0};
    assert(NxInspect(p,n,&fs) && fs.members==members);
    UINTN at=32,member=0,last=0;
    for (unsigned i=0;i<Nx32(p+16);i++) {
        if (Nx32(p+at)==0x80000035U) { if (!member) member=at; last=at; }
        at+=Nx32(p+at+4);
    }
    assert(member);
    if (members>1) {
        assert(last!=member);
        mutate(p,n,last+16,Nx64(p+member+16),8,0);
        mutate(p,n,last+8,Nx64(p+member+8),8,0);
        mutate(p,n,Nx64(p+last+16)+12,2,4,0);
        mutate(p,n,last+28,1,4,0);
        mutate(p,n,last+32+18,'0',2,0);
    }
    mutate(p,n,32+56,7,4,0);
    mutate(p,n,32+24,~0ULL,8,0);
    mutate(p,n,member+24,~0U,4,0);
    mutate(p,n,member+32,'q',1,0);
    mutate(p,n,member+16,n-16,8,0);
    mutate(p,n,member+8,fs.root,8,0);
    mutate(p,n,fs.kernel+12,11,4,0);
    mutate(p,n,fs.kernel+20,~0U,4,0);
    mutate(p,n,fs.kernel+32+4,0,4,0);
    mutate(p,n,fs.kernel+32+40,0,8,0);
    mutate(p,n,fs.config,0,8,1);
    mutate(p,n,fs.fixups+16,1,4,1);
    UINTN tab=fs.fixups+Nx32(p+fs.fixups+4);
    UINTN info=0;
    for (unsigned i=0;i<Nx32(p+tab);i++) {
        UINTN rel=Nx32(p+tab+4+i*4);
        if (rel) {info=tab+rel;break;}
    }
    assert(info);
    mutate(p,n,info+6,7,2,1);
    mutate(p,n,info+4,4096,2,1);
    mutate(p,n,info+8,1,8,1);
    UINTN page=0;
    while (page<DpaRead16(p+info+20) && DpaRead16(p+info+22+2*page)==65535) ++page;
    assert(page<DpaRead16(p+info+20));
    UINTN slot=info+22+2*page;
    UINTN chain=Nx64(p+info+8)+page*16384+DpaRead16(p+slot);
    mutate(p,n,slot,0x8001,2,1);
    mutate(p,n,chain,Nx64(p+chain)|(1ULL<<30),8,1);
    mutate(p,n,chain,0x3fffffff,8,1);
    assert(trial(p,n,1,12,auth,ordinary));
    printf("PASS %llu parser checks, %u members, formats 7 and 8: %u authenticated and %u other pointers each. Validation only.\n",count,members,auth,ordinary);
    free(p);
}
