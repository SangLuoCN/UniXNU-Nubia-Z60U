// SPDX-License-Identifier: BSD-2-Clause-Patent
// The RAM Data selector never enables UFS Data writes. This timer is separate
// from the platform deadline: stopping trace capture must not reboot iOS.
extern "C" bool zorn26_isolated_data_selected(void);
extern "C" unsigned zorn26_isolated_data_stage(void);
extern "C" void nx6_emit(unsigned,int,uint64_t,uint64_t);
extern "C" void nx26_diag_lane(unsigned,unsigned);
extern "C" void houji_framebuffer_counts(uint64_t *,uint64_t *);
extern "C" volatile uint64_t native_ram_block_reads, native_ram_block_writes;
extern "C" volatile uint64_t native_ram_block_resident_bytes, native_ram_block_failures;
static uint64_t nxRamOrigin;
static uint64_t nxTime(void) {
    const uint64_t start=__atomic_load_n(&nxRamOrigin,__ATOMIC_ACQUIRE);
    if (!start) return 0;
    const uint64_t now=mach_absolute_time();
    uint64_t ns=0;
    if (now>start) absolutetime_to_nanoseconds(now-start,&ns);
    return ns/1000;
}
static bool nxRamSelected(void) {
    int enabled=0,seconds=-1;
    return native_ufs_store_mode()==0 && zorn26_isolated_data_selected() &&
        PE_parse_boot_argn("nx721j-ram-log",&enabled,sizeof(enabled)) && enabled==1 &&
        PE_parse_boot_argn("zorn26_trial_seconds",&seconds,sizeof(seconds)) && seconds==0;
}
static void nxRamSample(void) {
    uint64_t swaps=0, presented=0;
    houji_framebuffer_counts(&swaps,&presented);
    nx6_emit(0x182,0,__atomic_load_n(&native_ram_block_resident_bytes,__ATOMIC_RELAXED),
        __atomic_load_n(&native_ram_block_failures,__ATOMIC_RELAXED));
    nx6_emit(0x183,0,__atomic_load_n(&native_ram_block_reads,__ATOMIC_RELAXED),
        __atomic_load_n(&native_ram_block_writes,__ATOMIC_RELAXED));
    nx6_emit(0x184,0,swaps,presented);
    nx6_emit(0x185,0,zorn26_isolated_data_stage(),nx6Slot);
}
