// SPDX-License-Identifier: BSD-2-Clause-Patent
#include "NX721JDisplayRecord28.h"
#include <cassert>
#include <thread>
#include <atomic>
#include <cstdio>
int main(){
    NxDisplay28::Record r;uint32_t sample[9]{};
    assert(!r.read(sample));
    std::atomic<bool> done{false};std::atomic<unsigned> accepted{0};
    std::thread producer([&]{
        for(unsigned i=1;i<200000;i++){
            uint32_t cells[9];for(unsigned j=0;j<9;j++)cells[j]=i*16+j;
            r.publish(cells);
        }
        done.store(true);
    });
    while(!done.load()){
        if(!r.read(sample))continue;
        for(unsigned j=0;j<9;j++)assert(sample[j]==sample[0]+j);
        ++accepted;
    }
    producer.join();assert(r.read(sample) && sample[0]==199999*16);
    for(unsigned j=0;j<9;j++)assert(sample[j]==sample[0]+j);
    assert(accepted.load());
    puts("PASS concurrent cadence publication rejects torn samples and preserves final record");
}
