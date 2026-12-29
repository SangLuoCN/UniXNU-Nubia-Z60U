// Host test of the code compiled into the diagnostic kernel.
#include "NX721JTerminal26.h"
#include <cassert>
#include <cstring>
#include <initializer_list>

struct OSObject { virtual ~OSObject() = default; };
struct OSString : OSObject {
    const char *s;
    explicit OSString(const char *v):s(v) {}
    bool isEqualTo(const char *rhs) const {return !strcmp(s,rhs);}
};
static const char *gIOProviderClassKey="class";
struct OSDictionary {
    OSObject *obj;
    OSObject *getObject(const char *key) {assert(key==gIOProviderClassKey); return obj;}
};
#define OSDynamicCast(type,obj) dynamic_cast<type *>(obj)
#include "NX721JServiceTrace26.inc"
static unsigned events[8][3], n;
extern "C" void nx6_emit(unsigned code,int err,uint64_t a,uint64_t b) {
    assert(err==0 && n<8 && a<=8 && b<16);
    events[n][0]=code; events[n][1]=unsigned(a);events[n++][2]=unsigned(b);
}
int main() {
    for(uint64_t hz:{1000000ULL,19200000ULL,24000000ULL,1000000000ULL}){
        uint64_t t=hz*80;
        for(unsigned r:{1u,2u,3u}){
            uint64_t span=(r==1?20:8)*hz;
            assert(nx9_hold_ticks(r,hz,t,t,0)==span);
            assert(nx9_hold_ticks(r,hz,t,t+hz,t+300*hz)==span-hz);
            assert(nx9_hold_ticks(r,hz,t,t+hz,t+hz+1)==1);
            assert(!nx9_hold_ticks(r,hz,t,t+1,t+1));
            assert(!nx9_hold_ticks(r,hz,t,t+span,0));
            assert(!nx9_hold_ticks(r,hz,t,t+span+1,0));
            assert(!nx9_hold_ticks(r,hz,t,t-1,0));
            assert(!nx9_hold_ticks(r,hz,UINT64_MAX-5,10,0));
        }
    }
    assert(!nx9_hold_ticks(2,0,0,0,0) && !nx9_hold_ticks(3,UINT64_MAX,0,0,0));
    assert(strstr(nx9_title(1,8),"TIME LIMIT") && strstr(nx9_title(3,8),"HALT"));
    OSObject other;
    OSString a("AppleMobileFileIntegrity"), b("AppleMobileFileIntegrity2");
    OSDictionary dict{nullptr};
    assert(!nx9_exact_provider(nullptr) && !nx9_exact_provider(&dict));
    dict.obj=&other;assert(!nx9_exact_provider(&dict));
    dict.obj=&b;assert(!nx9_exact_provider(&dict));
    dict.obj=&a;assert(nx9_exact_provider(&dict) && dict.obj==&a);
    gIOProviderClassKey=nullptr;assert(!nx9_exact_provider(&dict));
    assert(!nx9_match_bits() && !n && strstr(nx9_title(2,0),"N/A"));
    nx9_observe(1);assert(!n && strstr(nx9_title(2,1),"REGISTER"));
    nx9_loader_point(1);nx9_loader_point(2);
    nx9_observe(2);nx9_observe(2);nx9_observe(8);nx9_observe(4);
    assert(n==5 && nx9_match_bits()==15);
    for(unsigned i=0;i<n;i++){
        assert(events[i][0]==(i<2?0x150u:0x151u));
        const unsigned a[]={1,2,2,8,4},b[]={1,1,3,11,15};
        assert(events[i][1]==a[i] && events[i][2]==b[i]);
    }
    assert(strstr(nx9_title(2,2),"LIST") && strstr(nx9_title(2,4),"AMFI FOUND"));
    assert(strstr(nx9_title(2,8),"NOT FOUND") && strstr(nx9_title(2,12),"MIXED"));
}
