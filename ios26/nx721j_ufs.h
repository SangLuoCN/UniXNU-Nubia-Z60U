/* NX721J, for the 23G90 DEVELOPMENT platform expert only.
 * Included from pe_init.c, after kernel VM initialization, before InitIOKit.
 * Disabled unless explicitly requested. Never touches a queue or sends a UPIU.
 */
#ifndef NX721J_XNU_UFS_H
#define NX721J_XNU_UFS_H

#include "survey.h"

static int
nx721j_property(const char *node, const char *name, void *dst, unsigned int bytes)
{
    DTEntry entry;
    const void *src = 0;
    unsigned int length = 0;
    if (SecureDTLookupEntry(0, node, &entry) != kSuccess ||
        SecureDTGetProperty(entry, name, &src, &length) != kSuccess ||
        !src || length != bytes) {
        return 0;
    }
    /* ADT properties are 4-byte aligned even for 64-bit ranges. */
    __builtin_memcpy(dst, src, bytes);
    return 1;
}

static int
nx721j_has_host(void)
{
    char product[sizeof("zte,nx721j")];
    char compat[sizeof("qcom,ufshc")];
    char status[sizeof("ok")];
    uint64_t ranges[3], reg[10];
    const char *hc = "/arm-io/ufshc";
    if (!nx721j_property("/product", "model", product, sizeof(product)) ||
        __builtin_memcmp(product, "zte,nx721j", sizeof(product)) ||
        !nx721j_property(hc, "compatible", compat, sizeof(compat)) ||
        __builtin_memcmp(compat, "qcom,ufshc", sizeof(compat)) ||
        !nx721j_property(hc, "status", status, sizeof(status)) ||
        __builtin_memcmp(status, "ok", sizeof(status)) ||
        !nx721j_property("/arm-io", "ranges", ranges, sizeof(ranges)) ||
        !nx721j_property(hc, "reg", reg, sizeof(reg))) {
        return 0;
    }
    return ranges[0] == 0 && ranges[1] <= NX721J_HCI_PA &&
        ranges[2] <= ~0ULL - ranges[1] && reg[0] == NX721J_HCI_PA - ranges[1] &&
        reg[1] == NX721J_HCI_BYTES && reg[0] <= ranges[2] &&
        reg[1] <= ranges[2] - reg[0];
}

static volatile struct nx721j_snapshot nx721j_ufs_snapshot;
static volatile int nx721j_ufs_result = -1;

static __attribute__((noinline)) void
nx721j_ufs_handoff(void)
{
    int enabled = 0;
    if (!PE_parse_boot_argn("nx721j-ufs-survey", &enabled, sizeof(enabled)) ||
        enabled != 1 || PAGE_SIZE != 16384 || !nx721j_has_host()) {
        return;
    }
    struct nx721j_snapshot sample = {{0}};
    /* io_map rounds 0x3000 to one page. Limit reads to the original window. */
    vm_offset_t va = io_map(NX721J_HCI_PA, NX721J_HCI_BYTES,
        VM_WIMG_IO, VM_PROT_READ, 1);
    if (!va) {
        nx721j_ufs_result = NX_UNAVAILABLE;
        return;
    }
    int result = nx721j_survey((const volatile uint32_t *)va,
        NX721J_HCI_BYTES, &sample, 0);
    ml_io_unmap(va, PAGE_SIZE);
    for (unsigned int i = 0; i < NX_COUNT; ++i) {
        nx721j_ufs_snapshot.words[i] = sample.words[i];
    }
    nx721j_ufs_result = result;
}
#endif
