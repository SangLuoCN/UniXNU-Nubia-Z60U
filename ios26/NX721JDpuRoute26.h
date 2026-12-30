// SPDX-License-Identifier: BSD-2-Clause-Patent
#pragma once
#include <stdint.h>
// APPS SMMU v2. An observation never grants ownership of a bank or a DMA mapping.
namespace NxDpuRoute26 {
struct Route { uint32_t slot,bank,smr,s2cr,attributes; };
enum class Result : unsigned { Confirmed, Layout, Missing, Ambiguous, Different, Changed, Untranslated };
template<class Read>
Result census(Read read,Route &out) {
    const auto id0=read(0x20), id1=read(0x24);
    const unsigned groups=id0&255u, banks=id1&255u;
    if(!groups || groups>128 || !banks || banks>128 || (id1>>31))return Result::Layout;
    unsigned hits=0;
    Route row{};
    bool shared=false;
    for(unsigned i=0;i<groups;i++){
        const auto v=read(0x800+i*4);
        if(!(v>>31))continue;
        const auto mask=(v>>16)&0x7fff;
        if(((v^0x1c00)&~(mask|2u)&0x7fff)!=0)continue;
        ++hits; row.slot=i;row.smr=v;row.s2cr=read(0xc00+4*i);
    }
    if(!hits)return Result::Missing;
    if(hits!=1)return Result::Ambiguous;
    if(row.smr!=0x80021c00u)return Result::Different;
    row.bank=row.s2cr&255u;
    if(row.bank>=banks || (row.s2cr&0x30000u))return Result::Untranslated;
    row.attributes=read(0x1800+4*row.bank);
    for(unsigned i=0;i<groups;i++){
        if(i==row.slot || !(read(0x800+i*4)>>31))continue;
        const auto route=read(0xc00+4*i);
        if((route&0x300ffu)==row.bank)shared=true;
    }
    if(shared)return Result::Ambiguous;
    if(!(row.attributes&1))return Result::Different;
    out=row;
    return Result::Confirmed;
}
template<class Read>
Result sample(Read read,Route &out) {
    Route a{},b{};
    auto result=census(read,a);
    if(result!=Result::Confirmed)return result;
    if(census(read,b)!=result || a.smr!=b.smr || a.s2cr!=b.s2cr ||
       a.slot!=b.slot || a.bank!=b.bank || a.attributes!=b.attributes)return Result::Changed;
    out=a;
    return result;
}
}
