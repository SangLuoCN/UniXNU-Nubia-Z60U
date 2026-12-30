// SPDX-License-Identifier: BSD-2-Clause-Patent
#pragma once
#include <stdint.h>
#include "HoujiSmemSurvey.h"
#include "NX721JPowerData12.h"

namespace NxPower12 {
// Use only immutable socinfo item 137. No fuse, mailbox or HW mutex writes.
// Reject missing or changing data, including the header and item location.
struct Info {
    uint32_t offset,bytes,format,soc,feature,product;
    bool same(const Info &r) const {
        return offset==r.offset && bytes==r.bytes && format==r.format &&
            soc==r.soc && feature==r.feature && product==r.product;
    }
};
inline int readInfo(HoujiSmemReader &r,Info &value) {
    HoujiSmemPart p{};
    int err=houji_smem_partition_ro(&r,0xfffe,0xfffe,&p);
    if(err)return err;
    Info v{};
    err=houji_smem_item_ro(&r,&p,137,&v.offset,&v.bytes);
    if(err)return err;
    if(v.bytes<184 || v.bytes>r.size || v.offset>r.size-v.bytes || (v.offset&3))
        return HoujiSmemInvalid;
    if(!houji_smem_read(&r,v.offset,&v.format) || !houji_smem_read(&r,v.offset+4,&v.soc) ||
       !houji_smem_read(&r,v.offset+176,&v.feature) || !houji_smem_read(&r,v.offset+180,&v.product))
        return HoujiSmemReadFailed;
    if(v.format<16 || v.format>=0x10000 || !validSoc(v.soc) || v.feature>0x100 ||
       (v.feature>=0xf1 && v.product>=0x7fffffff))return HoujiSmemInvalid;
    value=v;
    return HoujiSmemOk;
}
inline int select(HoujiSmemRead32 read,void *context,uint32_t &code) {
    HoujiSmemReader r{read,context,SmemBytes,0,16384,0,0};
    Info a{},b{};
    int err=readInfo(r,a);
    if(err)return err;
    __atomic_thread_fence(__ATOMIC_ACQUIRE);
    err=readInfo(r,b);
    if(err)return err;
    if(!a.same(b))return HoujiSmemChanged;
    code=a.feature|(a.feature>=0xf1 ? (a.product&0xffffu)<<16 : 0);
    return HoujiSmemOk;
}
}
