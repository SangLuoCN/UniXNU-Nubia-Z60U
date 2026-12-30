// Exercise the shipping encoder and K80 completion guard without USB hardware.
#include <cassert>
#include <cstdio>
#include <cstdlib>
#include "NX721JTrace26.h"
#include "NX721JLive5.h"
#include "ZornCdcLate270.h"

static unsigned pending(const NxLive5::Stream &s){
#ifdef NX_LIVE_MPSC28
 return s.pending();
#else
 return s.end-s.start;
#endif
}
static unsigned written(const NxLive5::Stream &s){
#ifdef NX_LIVE_MPSC28
 return s.written();
#else
 return s.end;
#endif
}
static NxLive5::Stream q{};
static uint8_t trial[16];
static uint64_t now;
static bool closing;
static unsigned produce(void *,char *out,unsigned cap,unsigned frame) {
    return q.next(out,cap,frame,now,trial,0,closing);
}
int main(int argc,char **argv) {
    assert(argc==2 && strlen(argv[1])==32);
    for(unsigned i=0;i<16;++i) {
        unsigned v=0;
        assert(sscanf(argv[1]+i*2,"%02x",&v)==1);
        trial[i]=uint8_t(v);
    }
    ZornCdcStream201 s{};
    assert(zorn_cdc_next201(&s,false,false,0,produce,nullptr)==1);
    fwrite(s.bytes,1,s.length,stdout);
    NxTrace::Event e{};
    while(fread(&e,1,sizeof(e),stdin)==sizeof(e)) {
        q.push(e);
        if(pending(q)>2048) {
            now+=1000000;
            assert(zorn_cdc_next270(&s,true,false,s.length,produce,nullptr)==1);
            fwrite(s.bytes,1,s.length,stdout);
        }
    }
    assert(!q.lost && written(q)>1000);
    now=300000000;
    while(pending(q)!=0) {
        const auto prev=s;
        assert(!zorn_cdc_next270(&s,true,true,s.length,produce,nullptr));
        assert(!zorn_cdc_next270(&s,true,false,s.length-1,produce,nullptr));
        assert(!memcmp(&prev,&s,sizeof(s)));
        assert(zorn_cdc_next270(&s,true,false,s.length,produce,nullptr)==1);
        fwrite(s.bytes,1,s.length,stdout);now+=1000000;
    }
    assert(!zorn_cdc_next270(&s,true,false,s.length,produce,nullptr));
    now=1790000000;closing=true;
    assert(zorn_cdc_next270(&s,true,false,s.length,produce,nullptr)==1);
    fwrite(s.bytes,1,s.length,stdout);
    assert(q.finished && !q.lost && s.frames<1850);
    static NxLive5::Stream longRun{};
    unsigned frame=0;
    char block[3072];
    assert(longRun.next(block,sizeof(block),frame++,0,trial,0,false)==64);
    for(unsigned sec=1;sec<=1790;++sec) {
        for(unsigned j=0;j<16;++j)longRun.push({1000000ULL*sec,0x184,0,sec,j});
        assert(longRun.next(block,sizeof(block),frame++,1000000ULL*sec,trial,0,sec==1790)==576);
    }
    assert(longRun.sent==1790*16 && !longRun.lost && longRun.finished);
    static NxLive5::Stream over{};
    for(unsigned j=0;j<NxLive5::Slots+7;++j)over.push({j,0x194,0,0,0});
#ifdef NX_LIVE_MPSC28
    assert(over.lost==7 && over.start==0);
    over.push({0,0,0,0,0});assert(over.lost==8);
#else
    assert(over.lost==7 && over.start==7);
    assert(over.take()); over.push({0,0,0,0,0}); over.release(); assert(over.lost==8);
#endif
    assert(over.next(block,sizeof(block),0,0,trial,0,false)==64);
    assert(over.next(block,sizeof(block),1,1,trial,0,false)==3072);
    memcpy(&e,block+64,32);
#ifdef NX_LIVE_MPSC28
    assert(e.timeUs==0);
#else
    assert(e.timeUs==7);
#endif
}
