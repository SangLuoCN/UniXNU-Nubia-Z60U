// SPDX-License-Identifier: BSD-2-Clause-Patent
// Independent cells above the bottom 480 rows used by PID 1. No screen I/O
// from an interrupt, a panic handler or a UFS critical section.
void nx26_diag_lane(unsigned lane,unsigned value);
void nx26_diag_lane(unsigned lane,unsigned value)
{
    if (lane>2 || value>255 || __atomic_load_n(&panicReason236.state,__ATOMIC_ACQUIRE)) return;
    Hjt26Surface s;
    uintptr_t base=(uintptr_t)vinfo.v_baseaddr;
    size_t bytes=(size_t)vinfo.v_rowbytes*vinfo.v_height;
    if ((base>>48)!=0xffff || !hjt26_surface(&s,base,vinfo.v_width,vinfo.v_height,
        vinfo.v_rowbytes,vinfo.v_depth,bytes) || s.width!=1116 || s.height!=2480) return;
    static const unsigned char seg[16]={63,6,91,79,102,109,125,7,127,111,119,124,57,94,121,113};
    static const unsigned char rect[7][4]={{12,0,56,12},{68,12,12,52},{68,76,12,52},
        {12,128,56,12},{0,76,12,52},{0,12,12,52},{12,64,56,12}};
    unsigned x=126+lane*320,y=s.height-660;
    rsc_stage_rect(&s,x,y,224,164,0xff000000);
    for(unsigned i=0;i<2;++i){
        unsigned bits=seg[(value>>((1-i)*4))&15];
        for(unsigned j=0;j<7;++j) if(bits&(1u<<j))
            rsc_stage_rect(&s,x+20+104*i+rect[j][0],y+12+rect[j][1],
                rect[j][2],rect[j][3],0xffffffff);
    }
    __asm__ volatile("dsb sy" ::: "memory");
}
