// Exercise the production callbacks via the host storage adapter.
#include "test_decmpfs26.c"
static void put_be(uint8_t *p, uint32_t x){
    p[0]=x>>24;p[1]=x>>16;p[2]=x>>8;p[3]=x;
}
static void put_le(uint8_t *p, uint32_t x){memcpy(p,&x,4);}
static void init(uint8_t *p,unsigned kind,uint64_t len){
    put_le(p,DECMPFS_MAGIC);put_le(p+4,kind);memcpy(p+8,&len,8);
}
int main(void){
    uint64_t got=0;
    uint8_t a[32]={0},r[512]={0},out[32]={0};
    init(a,9,3);memcpy(a+16,"\xcc""abc",4);
    assert(!read_nx7(a,20,NULL,0,0,32,out,&got) && got==3 && !memcmp(out,"abc",3));
    assert(!read_nx7(a,20,NULL,0,3,1,out,&got) && !got);
    assert(read_nx7(a,20,NULL,0,-1,1,out,&got));
    assert(read_nx7(a,19,NULL,0,0,1,out,&got));
    a[16]=0;assert(read_nx7(a,20,NULL,0,0,3,out,&got));
    init(a,4,3);put_be(r,256);put_be(r+4,276);put_be(r+8,20);put_be(r+12,50);
    put_be(r+256,16);put_le(r+260,1);put_le(r+264,12);put_le(r+268,4);memcpy(r+272,"\xff""abc",4);
    assert(!read_nx7(a,16,r,326,1,4,out,&got) && got==2 && !memcmp(out,"bc",2));
    for(unsigned j=0;j<326;j++)assert(read_nx7(a,16,r,j,0,3,out,&got));
    const unsigned fields[]={0,4,8,12,256,260,264,268};
    for(unsigned i=0;i<sizeof(fields)/sizeof(*fields);i++){
        unsigned j=fields[i];r[j]^=128;assert(read_nx7(a,16,r,326,0,3,out,&got));r[j]^=128;
    }
    r[272]=0x78;assert(read_nx7(a,16,r,326,0,3,out,&got));
    put_le(r+264,0xffffffff);assert(read_nx7(a,16,r,326,0,1,out,&got));
    init(a,14,3);put_le(r,8);put_le(r+4,12);memcpy(r+8,"\xff""abc",4);
    assert(!read_nx7(a,16,r,12,0,3,out,&got) && got==3 && !memcmp(out,"abc",3));
    r[8]=0;assert(read_nx7(a,16,r,12,0,3,out,&got));
    put_le(r+4,1);assert(read_nx7(a,16,r,12,0,2,out,&got));
    init(a,14,UINT64_MAX);assert(read_nx7(a,16,r,12,0,3,out,&got));
    init(a,3,3);assert(read_nx7(a,16,r,12,0,3,out,&got));
    init(a,9,3);a[0]^=1;assert(read_nx7(a,20,NULL,0,0,3,out,&got));
    puts("PASS stored blocks, EOF, bad magic/type, truncated input, invalid size/offset/table, broken stream and bounds");
}
