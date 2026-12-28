// Offline tests. All storage operations are on in-memory arrays.
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include "ZornPlatformGptPins26.h"
#include "ZornDataStorePolicy.h"

static bool allowed(uint32_t lba,unsigned blocks,bool opened=true) {
    uint8_t u[32]={1,0x20};
    for (int j=0;j<4;j++) {
        u[15-j]=uint8_t((blocks*4096)>>(8*j));
        u[21-j]=uint8_t(lba>>(8*j));
    }
    u[16]=0x2a; u[17]=8; u[24]=blocks;
    return zornDataCommandAllowedForWindow(u,32,1,blocks*4096,2,opened,
            kZornUnixnuFirst+59ULL*262144+1,1048576+32);
}
int main(int argc,char **argv) {
    assert(argc==3);
    uint8_t a[24576],b[20480];
    FILE *f=fopen(argv[1],"rb");
    assert(f && fread(a,1,sizeof(a),f)==sizeof(a));
    fclose(f);
    f=fopen(argv[2],"rb");
    assert(f && fread(b,1,sizeof(b),f)==sizeof(b));
    fclose(f);
    using namespace ZornPlatformGpt26;
    assert(primary(a+4096,a+8192) && backup(b+16384,b));
    a[4096+72]^=1;
    assert(!primary(a+4096,a+8192));
    b[12*128+32]^=1;
    assert(!backup(b+16384,b));
    const uint32_t base=kZornUnixnuFirst+59ULL*262144;
    const uint32_t last=base+1048576+32;
    assert(!allowed(base,1) && !allowed(base+1,1,false));
    assert(allowed(base+1,32) && allowed(last,1));
    assert(!allowed(last,2) && !allowed(last+1,1) && !allowed(base+1,33));
    assert(!allowed(LogLba,1) && !allowed(kZornUnixnuFirst+4194304,1));
    assert(!allowed(0,1) && !allowed(0xffffffffU,1) && !allowed(kZornUnixnuLast,1));
    puts("PASS dual GPT snapshots, corruption rejection, bounded Data command filter");
}
