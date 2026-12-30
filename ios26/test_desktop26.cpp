// Run test_desktop26.py with the captured Mercury RuntimeSnapshot-home.atx.
#include <algorithm>
#include <cassert>
#include <chrono>
#include <cstdio>
#include <random>
#include <vector>
#include "NX721JDesktop26.h"
#include "ZornPanelSampling383.h"
#include "panel-under-test.inc"
using namespace NXDesktop26;
using Bytes=std::vector<uint8_t>;
struct IO {
    Bytes src,buffer,hashed;
    unsigned failAt=UINT32_MAX,calls=0,allocs=0,limit=UINT32_MAX,bases=0;
    bool reject=false,shorten=false,hole=false;
    bool present(unsigned i) {return !hole || i%11!=2;}
    bool fetch(unsigned i,unsigned n,uint8_t *p) {
        if (++calls==failAt) return false;
        assert(n && n<=32);
        for(unsigned j=0;j<n;++j)assert(present(i+j));
        memcpy(p,src.data()+uint64_t(i>=home?i-home:i)*block,n*block);
        return true;
    }
    bool base(unsigned i,uint8_t *p){++bases;memcpy(p,src.data()+i*block,block);return true;}
    uint8_t *allocate(){if (++allocs>limit)return nullptr;return new uint8_t[block];}
    void release(uint8_t *p){delete[] p;}
    void hash(uint8_t *p,unsigned n){hashed.insert(hashed.end(),p,p+n);}
    bool match(){return !reject && hashed.size()==homeBytes && !memcmp(hashed.data(),src.data(),homeBytes);}
    size_t read(uint64_t off,void *p,size_t n){n-=shorten;memcpy(p,buffer.data()+off,n);return n;}
    size_t copy(uint64_t off,const void *p,size_t n){memcpy(buffer.data()+off,p,n);return n;}
};
static void clear(RamSparseDisk &disk) {
    for(unsigned i=0;i<disk.bytes/block;++i) {
        delete[] disk.pages[i]; disk.pages[i]=nullptr;
    }
    disk.resident=0;
}
static void storage() {
    std::mt19937 gen(42);
    std::vector<uint8_t*> pointers(160);
    RamSparseDisk disk{pointers.data(),160*block,0};
    IO io; io.src.resize(disk.bytes);io.buffer.resize(32*block);
    Bytes scratch(32*block);
    for(auto &x:io.src)x=gen();
    auto reference=io.src;
    Stats stats{}; Error err;
    auto tx=[&](bool write,uint64_t at,uint64_t n){
        return transfer(disk,write,at,n,scratch.data(),32,io,err,stats);
    };
    assert(tx(false,0,32*block)==32*block && io.calls==1 && !memcmp(io.buffer.data(),io.src.data(),32*block));
    io.failAt=2;
    assert(!tx(false,0,32*block) && err==Error::BaseRead);
    io.shorten=true;
    assert(!tx(true,0,block) && err==Error::ShortCopy && !disk.pages[0]);
    io.shorten=false;io.limit=0;
    assert(!tx(true,0,block) && err==Error::NoMemory && !disk.pages[0]);
    io.limit=UINT32_MAX;
    assert(tx(true,0,32*block)==32*block && !io.bases && io.calls==2);
    clear(disk);io.hole=true;
    for(unsigned t=0;t<5000;++t) {
        size_t start=(gen()%320)*512, n=std::min<size_t>(512*(1+gen()%256),disk.bytes-start);
        bool write=(gen()%7)==0;
        if(write) {
            std::fill_n(io.buffer.begin(),n,gen()%256);
            memcpy(reference.data()+start,io.buffer.data(),n);
        }
        assert(tx(write,start,n)==n && err==Error::None);
        if(!write)assert(!memcmp(reference.data()+start,io.buffer.data(),n));
    }
    assert(!tx(true,disk.bytes-1,2) && err==Error::Invalid);
    clear(disk);
    puts("PASS 5000 mixed requests, holes, RAM overrides, short copy, allocation failure, failed read, bounds; 128KiB read 1 call, fresh write 0 base reads");
}
static void wallpaper(const char *path) {
    IO io; io.src.resize(homePages*block,0x5a);
    FILE *file=fopen(path,"rb");assert(file);
    assert(fread(io.src.data(),1,homeBytes,file)==homeBytes);fclose(file);
    Bytes scratch(32*block);
    std::vector<uint8_t*> pointers(home+homePages);
    RamSparseDisk disk{pointers.data(),uint64_t(pointers.size())*block,0};
    for(int test:{2,3,4,5,0}) {
        io.hashed.clear();io.calls=0;io.allocs=0;
        io.hole=test==2; io.failAt=test==3?17:UINT32_MAX;
        io.limit=test==4?501:UINT32_MAX; io.reject=test==5;
        assert(prepare(disk,scratch.data(),32,io)==test);
        if(test) {
            assert(!disk.resident && std::all_of(pointers.begin(),pointers.end(),[](auto p){return !p;}));
        }
    }
    assert(io.calls==25 && disk.resident==homePages*block);
    for(unsigned i=0;i<homePages*block;++i) {
        const uint8_t value=disk.pages[home+i/block][i%block];
        if(i>=astcStart && i<astcStart+astcBytes && i%16>=8 && i%16<14)
            assert(value>0 && value<255 && value==disk.pages[home+i/block][(i%block)^1]);
        else assert(value==io.src[i]);
    }
    clear(disk);
    puts("PASS 198112 ASTC blocks, header, alpha, trailer, slack and rollback on 4 failures");
}
static void panel() {
    std::mt19937 gen(70);
    uint32_t input[1206],col[1140],out[1140],ref[1140];
    uint16_t weights[1140];
    ZornPanelSampling383::Cache cache{};
    assert(ZornPanelSampling383::columns(cache,{0,1140,0,1140,1206,0,true},col,weights));
    for(unsigned round=0;round<12000;++round) {
        for(auto &v:input)v=gen();
        unsigned start=round<1140?round:gen()%1140;
        unsigned len=round<1140?1140-start:gen()%(1141-start);
        renderFilteredSpan(input,col+start,weights+start,ref,len);
        renderPanelSpan(input,col+start,weights+start,out,len,start,1140,1206);
        assert(!memcmp(out,ref,len*4));
    }
    puts("PASS 12000 full, cropped and partial filtered rows against K80 scalar reference");
    for(unsigned pass=0;pass<6;++pass) {
        auto begin=std::chrono::steady_clock::now();
        for(unsigned i=0;i<40000;++i) {
            input[1199]=i;
            if(pass%2)renderPanelSpan(input,col+12,weights+12,out,1116,12,1140,1206);
            else renderFilteredSpan(input,col+12,weights+12,out,1116);
            asm volatile(""::"r"(out):"memory");
        }
        double ms=std::chrono::duration<double,std::milli>(std::chrono::steady_clock::now()-begin).count();
        printf("%s %.2f ms\n",pass%2?"NX":"K80-table",ms);
    }
}
int main(int argc,char **argv){assert(argc==2);storage();wallpaper(argv[1]);panel();}
