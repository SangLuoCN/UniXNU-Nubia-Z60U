#include <cassert>
#include <cstdio>
#include "NX721JDpuRoute26.h"
using namespace NxDpuRoute26;
int main(){
    uint32_t mm[0x2000/4]={};
    mm[0x20/4]=0x4c017e6b;mm[0x24/4]=0x60000047;
    auto read=[&](unsigned off){assert(!(off&3) && off<sizeof(mm));return mm[off/4];};
    Route r{};
    assert(sample(read,r)==Result::Missing);
    mm[0x800/4+7]=0x80021c00;
    mm[0xc00/4+7]=8;
    mm[0x1800/4+8]=1;
    assert(sample(read,r)==Result::Confirmed && r.slot==7 && r.bank==8);
    mm[0x800/4+9]=0x80000040;
    mm[0xc00/4+9]=8;
    assert(sample(read,r)==Result::Ambiguous);
    mm[0xc00/4+9]=9;
    assert(sample(read,r)==Result::Confirmed);
    mm[0x800/4+9]=0x80001c02;
    assert(sample(read,r)==Result::Ambiguous);
    mm[0x800/4+9]=0;
    mm[0xc00/4+7]=0x10008;
    assert(sample(read,r)==Result::Untranslated);
    mm[0xc00/4+7]=8;
    unsigned seen=0;
    assert(sample([&](unsigned off){
        if(off==0x20 && ++seen==2)mm[0x800/4+7]=0;
        return read(off);
    },r)==Result::Changed);
    mm[0x20/4]=0xff;
    assert(sample(read,r)==Result::Layout);
    puts("PASS read-only SMMU census, non-K80 slot and bank, missing, ambiguous, USB alias, changed route, bounds");
}
