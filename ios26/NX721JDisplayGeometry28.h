// SPDX-License-Identifier: BSD-2-Clause-Patent
#ifndef NX721J_DISPLAY_GEOMETRY28_H
#define NX721J_DISPLAY_GEOMETRY28_H
#include <stdint.h>
namespace NxDisplay28 {
constexpr uint32_t Width=1206,Height=2622,PanelWidth=1116,PanelHeight=2480;
constexpr uint32_t PhysicalPitch=4464,LogicalPitch=4864,Page=16384;
constexpr uint64_t Front=0xe3940000,Back=0xe4940000,Limit=0xe6440000;
constexpr uint64_t NativeBytes=uint64_t(PhysicalPitch)*PanelHeight;
constexpr uint64_t LogicalBytes=uint64_t(LogicalPitch)*Height;
constexpr uint64_t BackBytes=(LogicalBytes+Page-1)&~uint64_t(Page-1);
static_assert(PhysicalPitch==PanelWidth*4 && LogicalPitch>=Width*4);
static_assert(Front+NativeBytes<Back && Back+BackBytes<=Limit);
static_assert(BackBytes==12763136);

inline uint32_t clamp(int64_t n,uint32_t extent){
    return n<0?0:n>=extent?extent-1:uint32_t(n);
}
inline uint32_t nativeX(uint32_t logicalX){
    const int64_t center=int64_t(PanelWidth)*Height-int64_t(Width)*PanelHeight;
    const int64_t n=int64_t(2*logicalX+1)*PanelHeight+center;
    return clamp(n<0?-1:n/(2*Height),PanelWidth);
}
inline uint32_t nativeY(uint32_t logicalY){
    return clamp(uint64_t(2*logicalY+1)*PanelHeight/(2*Height),PanelHeight);
}
inline uint32_t phase(uint32_t at,bool horizontal){
    const int64_t center=horizontal?int64_t(Width)*PanelHeight-int64_t(PanelWidth)*Height:0;
    const int64_t n=(int64_t(2*at+1)*Height+center-PanelHeight)*128;
    const auto extent=horizontal?Width:Height;
    if(n<=0)return 0;
    const int64_t value=n/PanelHeight,maximum=int64_t(extent-1)*256;
    return uint32_t(value>maximum?maximum:value);
}
inline uint32_t mix(uint32_t a,uint32_t b,uint32_t w){
    uint32_t v=0;
    for(unsigned c=0;c<4;c++)v|=((((a>>(8*c))&255)*(256-w)+((b>>(8*c))&255)*w)>>8)<<(8*c);
    return v;
}
}

#endif
