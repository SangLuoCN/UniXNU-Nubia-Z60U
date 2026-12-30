#include "NX721JHomePolicy26.h"
#include <cassert>
#include <cstdio>
#include <initializer_list>
int main() {
    using namespace NXHome;
    assert(valid({120,3,30}) && valid({60,1,30}) && valid({60,0,30}) && valid({600,3,120}));
    assert(!valid({9,1,30}) && !valid({601,1,30}) && !valid({60,4,30}));
    assert(!valid({60,1,4}) && !valid({60,1,121}) && !valid({~0u,~0u,~0u}));
    for (int press : {0,-1}) for (int release : {0,-1}) {
        unsigned phase=0;
        auto r=pulse([&](bool down) {
            assert((phase==0 && down) || (phase==2 && !down));
            ++phase; return down?press:release;
        },[&](unsigned ms) { assert(phase==1 && ms==100); ++phase; });
        assert(phase==3 && r.down==press && r.up==release);
    }
    puts("PASS Home policy bounds; 100ms down/up ordering; release attempted after failed press");
}
