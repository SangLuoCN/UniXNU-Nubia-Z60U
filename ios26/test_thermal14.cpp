#include <cassert>
#include <cstdio>
#include <cstdint>
#include "ZornEpssCap443.h"
namespace E=ZornEpssCap443;
struct Port{
    unsigned votes[E::DomainCount][3]{};
    unsigned writes=0;
    bool corrupt=false,reject=false;
    Port(){
        for(unsigned d=0;d<E::DomainCount;d++)
            for(auto &v:votes[d])v=E::Domains[d].rows-1;
    }
    bool read(unsigned index,unsigned off,uint32_t &v){
        assert(index<E::DomainCount);
        auto &d=E::Domains[index];
        if(off==E::Enabled || off==E::DcvsControl)v=1;
        else if(off==E::DomainState)v=d.table[votes[index][0]];
        else if(off>=E::FrequencyLut && off<=E::FrequencyLut+4*d.rows){
            unsigned i=(off-E::FrequencyLut)/4;
            v=(1u<<30)|(d.cores<<16)|d.table[i<d.rows?i:d.rows-1];
            if(corrupt && index==3 && i==d.rows-1)v^=1;
        }else if(off>=E::PerfRequest && off<E::PerfRequest+4*d.cores)v=votes[index][(off-E::PerfRequest)/4];
        else return false;
        return true;
    }
    bool write(unsigned d,unsigned off,uint32_t v){
        assert(d<E::DomainCount && !(off&3) && off>=E::PerfRequest && off<E::PerfRequest+4*E::Domains[d].cores);
        auto &value=votes[d][(off-E::PerfRequest)/4];
        assert(v<value && E::Domains[d].table[v]<=E::Domains[d].capL);
        ++writes;
        if(!reject)value=v;
        return true;
    }
};
int main(){
    Port p;E::Plan plan{};uint64_t result=0;
    p.corrupt=true;
    assert(E::lower(p,plan,result)==E::Status::Refused && p.writes==0);
    p.corrupt=false;
    p.votes[0][0]=0;
    assert(E::lower(p,plan,result)==E::Status::Verified && p.writes==7 && !p.votes[0][0]);
    assert(E::observe(p,plan,result));
    assert(E::lower(p,plan,result)==E::Status::Verified && p.writes==7);
    Port bad;bad.reject=true;
    assert(E::lower(bad,plan,result)==E::Status::Uncertain && bad.writes==1);
    puts("PASS K80 EPSS cap simulated: reject mismatched table before writes, no increases, unchanged re-entry, failed readback stops");
}
