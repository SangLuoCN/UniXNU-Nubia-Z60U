// SPDX-License-Identifier: BSD-2-Clause-Patent
#pragma once
#include <stdint.h>
#include <stddef.h>

namespace NxPixelAudit24 {
inline uint32_t mix(uint32_t a,uint32_t b,unsigned w) {
    uint32_t result=0;
    for(unsigned ch=0;ch<4;ch++)
        result|=((((a>>(ch*8))&255)*(256-w)+((b>>(ch*8))&255)*w)/256)<<(ch*8);
    return result;
}
struct Frame {
    uint32_t checked=0,mismatch=0,sourceMoved=0,aliasMismatch=0,aliasChecked=0;
    uint32_t sourceSum=0,destSum=0,sourceWhite=0,destWhite=0,transparent=0;
    void note(uint32_t expected,uint32_t got) {
        __atomic_fetch_add(&checked,1u,__ATOMIC_RELAXED);
        if(expected!=got)__atomic_fetch_add(&mismatch,1u,__ATOMIC_RELAXED);
        const auto sum=[](uint32_t v){return (v&255)+((v>>8)&255)+((v>>16)&255);};
        __atomic_fetch_add(&sourceSum,sum(expected),__ATOMIC_RELAXED);
        __atomic_fetch_add(&destSum,sum(got),__ATOMIC_RELAXED);
        if((expected&0xffffff)==0xffffff)__atomic_fetch_add(&sourceWhite,1u,__ATOMIC_RELAXED);
        if((got&0xffffff)==0xffffff)__atomic_fetch_add(&destWhite,1u,__ATOMIC_RELAXED);
        if((expected>>24)!=255)__atomic_fetch_add(&transparent,1u,__ATOMIC_RELAXED);
    }
    void copy(const uint8_t *from,const uint8_t *to,size_t bytes){
        if(bytes<4)return;
        for(unsigned i=0;i<64;i++){
            const size_t off=((uint64_t(i)*(bytes-4)/63)&~size_t(3));
            const auto a=*reinterpret_cast<const volatile uint32_t *>(from+off);
            const auto b=*reinterpret_cast<const uint32_t *>(to+off);
            if(a!=b)__atomic_fetch_add(&sourceMoved,1u,__ATOMIC_RELAXED);
        }
    }
};
// The exact row transforms are computed independently of the optimized
// repeat, flat-fill and pair-blending paths. The destructor covers continue.
template<class Job> struct Row {
    const Job &j;unsigned y,pitch,width,height;Frame &frame;
    ~Row(){
        if(j.logical || width!=1116 || height!=2480 || pitch!=4464)return;
        int yi=-1;
        for(unsigned k=0;k<8;k++)if(y==(2*k+1)*height/16)yi=int(k);
        if(yi<0)return;
        const auto at=[](int64_t i,int64_t in,int64_t out){
            const int64_t v=((2*i+1)*in-out)*128/out;
            return v<0?int64_t(0):v>(in-1)*256?(in-1)*256:v;
        };
        const auto pixel=[&](unsigned x,unsigned row){
            return *reinterpret_cast<const uint32_t *>(j.pixels+uint64_t(j.sy+row)*j.stride+uint64_t(j.sx+x)*4);
        };
        for(unsigned k=0;k<8;k++){
            const unsigned x=(2*k+1)*width/16;
            if(int(x)<j.cx0 || int(x)>=j.cx1 || int(y)<j.visibleRowFirst || int(y)>=j.visibleRowEnd)continue;
            uint32_t expected=0;
            if(j.unscaled)expected=pixel(x-j.px0,y-j.py0);
            else if(j.filter){
                const auto vx=at(int(x)-j.px0,j.sw,j.px1-j.px0);
                const auto vy=at(int(y)-j.py0,j.sh,j.py1-j.py0);
                const unsigned x0=vx>>8,y0=vy>>8;
                const unsigned x1=x0+1<unsigned(j.sw)?x0+1:x0,y1=y0+1<unsigned(j.sh)?y0+1:y0;
                expected=mix(mix(pixel(x0,y0),pixel(x0,y1),vy&255),
                             mix(pixel(x1,y0),pixel(x1,y1),vy&255),vx&255);
            }else{
                // Nearest-neighbour tables include the logical source X.
                expected=pixel(uint64_t(x-j.px0)*j.sw/(j.px1-j.px0),
                               uint64_t(y-j.py0)*j.sh/(j.py1-j.py0));
            }
            const auto actual=*reinterpret_cast<const volatile uint32_t *>(j.target+uint64_t(y)*pitch+uint64_t(x)*4);
            frame.note(expected,actual);
        }
    }
};
}
