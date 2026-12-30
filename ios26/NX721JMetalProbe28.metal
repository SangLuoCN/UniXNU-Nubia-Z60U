// SPDX-License-Identifier: MIT
#include <metal_stdlib>
using namespace metal;
struct V { float4 p [[position]]; };
vertex V nx28_vertex(uint id [[vertex_id]]) {
    const float2 points[3]={float2(-1,-1),float2(3,-1),float2(-1,3)};
    V v;v.p=float4(points[id],0,1);return v;
}
fragment float4 nx28_fragment(V v [[stage_in]],constant uint &mode [[buffer(0)]],
                              texture2d<float> image [[texture(0)]]) {
    if(mode==1) {
        constexpr sampler nearest(coord::normalized,address::clamp_to_edge,filter::nearest);
        return image.sample(nearest,v.p.xy/32.0);
    }
    if(mode==2)return float4(0.25,0.125,0,0.5);
    if(mode==3)return float4(0.25,0.5,0.75,1);
    return float4(float(uint(v.p.x)&31)/31.0,float(uint(v.p.y)&31)/31.0,0.25,1);
}
struct Pair { float4 first [[color(0)]];float4 second [[color(1)]]; };
fragment Pair nx28_pair(V v [[stage_in]]) {
    Pair result;result.first=float4(0.25,0.5,0.75,1);result.second=float4(0.75,0.5,0.25,1);return result;
}
