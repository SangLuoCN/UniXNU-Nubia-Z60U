// SPDX-License-Identifier: BSD-2-Clause-Patent
// Reuse K80's bounded lower-only EPSS policy. Validate all four live LUTs
// before the first request. The clock driver never raises a frequency here.
static bool nx14LimitCpu(){
    namespace E=ZornEpssCap443;
    ZornEpssPort443 port{};
    E::Plan plan{};
    port.map();
    for(unsigned d=0;d<E::DomainCount;d++){
        auto *mapping=port.maps[d].get();
        if(!mapping || !mapping->getVirtualAddress() ||
           mapping->getPhysicalAddress()!=E::Domains[d].base || mapping->getLength()!=E::WindowSize ||
           (mapping->getMapOptions()&kIOMapCacheMask)!=kIOMapInhibitCache){
            nx6_emit(0x1f1,-1,d,0);return false;
        }
    }
    uint64_t packed=0;
    const auto status=E::lower(port,plan,packed);
    nx6_emit(0x1f1,int(status),packed,0);
    return status==E::Status::Verified;
}
