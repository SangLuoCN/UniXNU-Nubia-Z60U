// SPDX-License-Identifier: BSD-2-Clause-Patent
#ifndef NX721J_DISPLAY_RECORD28_H
#define NX721J_DISPLAY_RECORD28_H
#include <stdint.h>
namespace NxDisplay28 {
struct Record {
    unsigned sequence=0,cells[9]{};
    void publish(const uint32_t (&sample)[9]){
        __atomic_fetch_add(&sequence,1u,__ATOMIC_ACQ_REL);
        for(unsigned i=0;i<9;i++)__atomic_store_n(cells+i,sample[i],__ATOMIC_RELAXED);
        __atomic_fetch_add(&sequence,1u,__ATOMIC_RELEASE);
    }
    bool read(uint32_t *out)const {
        for(unsigned tries=0;tries<3;tries++){
            const auto before=__atomic_load_n(&sequence,__ATOMIC_ACQUIRE);
            if(!before || (before&1u))continue;
            for(unsigned i=0;i<9;i++)out[i]=__atomic_load_n(cells+i,__ATOMIC_RELAXED);
            __atomic_thread_fence(__ATOMIC_ACQUIRE);
            if(before==__atomic_load_n(&sequence,__ATOMIC_ACQUIRE))return true;
        }
        for(unsigned i=0;i<9;i++)out[i]=0;
        return false;
    }
};
}
#endif
