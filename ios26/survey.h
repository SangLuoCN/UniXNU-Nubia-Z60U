/* NX721J / SM8650. The caller must identify the board and map the live HCI
 * window. No SCSI, UIC, data DMA, clock, PHY, interrupt or ownership changes. */
#ifndef NX721J_SURVEY_H
#define NX721J_SURVEY_H
#include <stdint.h>
#define NX721J_HCI_PA 0x01d84000ULL
#define NX721J_HCI_BYTES 0x3000U
enum nx721j_fact { NX_CAP,NX_VER,NX_HCS,NX_HCE,NX_IS,NX_DBR,NX_RSR,NX_CAP2,NX_VER2,NX_HCS2,NX_HCE2,NX_COUNT };
enum nx721j_state { NX_UNAVAILABLE, NX_CHANGED, NX_DISABLED, NX_NO_DEVICE, NX_BUSY, NX_PRESENT };
struct nx721j_snapshot {uint32_t words[NX_COUNT];};
typedef void (*nx721j_progress)(unsigned, uint32_t, int);
static inline int nx721j_survey(volatile const uint32_t *regs, uint32_t length, struct nx721j_snapshot *s, nx721j_progress progress)
{
    static const uint8_t offset[NX_COUNT]={0x00,0x08,0x30,0x34,0x20,0x58,0x60,0x00,0x08,0x30,0x34};
    if (!regs || ((uintptr_t)regs & 3) || length < NX721J_HCI_BYTES || !s) return NX_UNAVAILABLE;
    for (unsigned i=0;i<NX_COUNT;++i) {
        if (progress) progress(i,offset[i],0);
        __asm__ volatile("dsb sy" ::: "memory");
        s->words[i]=regs[offset[i]/4];
        __asm__ volatile("dsb sy" ::: "memory");
        if (progress) progress(i,s->words[i],1);
        if (i==NX_VER && (s->words[NX_CAP]==~0U || !s->words[NX_VER] || s->words[NX_VER]==~0U)) return NX_UNAVAILABLE;
    }
    const uint32_t *r=s->words;
    if (r[NX_CAP]!=r[NX_CAP2] || r[NX_VER]!=r[NX_VER2] ||
        r[NX_HCE]!=r[NX_HCE2] || r[NX_HCS]!=r[NX_HCS2]) return NX_CHANGED;
    if ((r[NX_VER]>>8)<1 || (r[NX_VER]>>8)>5 || r[NX_HCS]==~0U || r[NX_HCE]==~0U) return NX_UNAVAILABLE;
    if (!(r[NX_HCE]&1)) return NX_DISABLED;
    if (!(r[NX_HCS]&1)) return NX_NO_DEVICE;
    if (r[NX_DBR]) return NX_BUSY;
    return NX_PRESENT;
}
#endif
