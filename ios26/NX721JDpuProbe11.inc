// SPDX-License-Identifier: BSD-2-Clause-Patent
// Export only a checked physical handoff, never a kernel pointer or a write lease.
extern "C" bool nx11Video(uint32_t *front, uint32_t *stride)
{
    uint64_t swaps = 0, presents = 0;
    houji_framebuffer_counts(&swaps, &presents);
    if (!swaps || !presents || !gFramebuffer || !vinfo.v_baseaddr ||
        vinfo.v_physaddr != 0xe3940000ULL || vinfo.v_width != 1116 ||
        vinfo.v_height != 2480 || vinfo.v_depth != 32 || vinfo.v_rowbytes != 4464)
        return false;
    *front = static_cast<uint32_t>(vinfo.v_physaddr);
    *stride = static_cast<uint32_t>(vinfo.v_rowbytes);
    return true;
}
