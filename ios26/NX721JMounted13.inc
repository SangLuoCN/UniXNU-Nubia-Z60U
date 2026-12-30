// SPDX-License-Identifier: BSD-2-Clause-Patent
// Invoked from the confirmed signed mount path only, after reserving the
// start-of-trace event. No sleep, USB dependency or storage callback here.
extern "C" void nx13MountedGpu()
{
    static unsigned once=0;
    unsigned empty=0;
    if(!__atomic_compare_exchange_n(&once,&empty,1u,false,__ATOMIC_ACQ_REL,__ATOMIC_ACQUIRE))
        return;
    auto *platform=IOService::getPlatform();
    const bool queued=platform && nx721j_gpu_platform_prepare26(platform);
    nx6_emit(0x1ed,queued?0:-1,platform?1u:0u,queued?1u:0u);
}
