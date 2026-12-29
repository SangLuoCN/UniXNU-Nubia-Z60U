// R5. Draw only on the original console surface. No logging to persistent media.
// Three two-digit hex fields are stage, detail and errno. All events are bounded.
static unsigned nx5_last;
void nx5_progress(unsigned phase, unsigned detail, int result);
void nx5_progress(unsigned phase, unsigned detail, int result)
{
    if (phase < 0xc0 || phase > 0xef || __atomic_load_n(&panicReason236.state,__ATOMIC_ACQUIRE))
        return;
    unsigned code = (phase << 16) | ((detail > 255 ? 255 : detail) << 8) |
                    ((unsigned)result > 255 ? 255 : (unsigned)result);
    unsigned prior = __atomic_load_n(&nx5_last, __ATOMIC_ACQUIRE);
    // No older events, repeated polling, or kernel cleanup may obscure a failure.
    if (prior >= code || prior >= 0xe00000 ||
        !__atomic_compare_exchange_n(&nx5_last,&prior,code,0,__ATOMIC_ACQ_REL,__ATOMIC_ACQUIRE))
        return;
    Hjt26Surface s;
    uintptr_t base = (uintptr_t)vinfo.v_baseaddr;
    size_t size = (size_t)vinfo.v_rowbytes * vinfo.v_height;
    if ((base >> 48) != 0xffff || !hjt26_surface(&s,base,vinfo.v_width,vinfo.v_height,
            vinfo.v_rowbytes,vinfo.v_depth,size) || s.width != 1116 || s.height != 2480)
        return;
    static const unsigned char seg[16] = {63,6,91,79,102,109,125,7,127,111,119,124,57,94,121,113};
    static const unsigned char rect[7][4] = {
        {15,0,80,15},{95,15,15,70},{95,100,15,70},{15,170,80,15},
        {0,100,15,70},{0,15,15,70},{15,85,80,15}
    };
    unsigned x = (s.width - 900) / 2, y = s.height - 480;
    rsc_stage_rect(&s,x,y,900,480,0xff000000);
    for (unsigned i = 0; i < 6; i++) {
        unsigned bits = seg[(code >> ((5-i)*4)) & 15];
        unsigned left = x + 24 + (i/2)*316 + (i%2)*125;
        for (unsigned j = 0; j < 7; j++)
            if (bits & (1u << j))
                rsc_stage_rect(&s,left+rect[j][0],y+148+rect[j][1],rect[j][2],rect[j][3],0xffffffff);
    }
    __asm__ volatile("dsb sy" ::: "memory");
}

// Mark the first user-mode call *after* launchd image activation only once.
void nx5_pid1_enter(unsigned code);
void nx5_pid1_enter(unsigned code)
{
    unsigned phase = __atomic_load_n(&nx5_last,__ATOMIC_ACQUIRE) >> 16;
    if (phase == 0xdc) nx5_progress(0xdd,0,0);
    else if (!phase) nx5_progress(0xc0,0,0);
    (void)code;
}
