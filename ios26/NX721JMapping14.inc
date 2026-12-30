// SPDX-License-Identifier: BSD-2-Clause-Patent
// Copy only the owner's completed snapshot. No map or device access here.
static void nx14Mapping(ZornGen7RegisterMaps26 *maps) {
    if(!maps){nx6_emit(0x1f0,-1,0,0);return;}
    const auto s=maps->readResult();
    const unsigned flags=(s.borrowAcquired?1u:0u)|(s.platformCaptureAttempted?2u:0u)|
        (s.platformInputsCaptured?4u:0u)|(s.mappingAttempted?8u:0u)|(s.mapsReady?16u:0u);
    const unsigned cx=(s.cxMappingAttempted?1u:0u)|(s.cxDescriptorCaptured?2u:0u)|
        (s.cxMapGuardReturned?4u:0u)|(s.cxMapCallReturned?8u:0u)|
        (s.cxMapObjectReturned?16u:0u)|(s.cxMapViewAccepted?32u:0u);
    uint64_t slots=0;
    int error=s.cxMapGuardReturned?s.cxMapGuardStatus:0;
    for(unsigned i=0;i<6;++i) {
        unsigned v=(s.shapeRead[i]?1u:0u)|(s.mapGuardReturned[i]?2u:0u)|
            (s.mapCallReturned[i]?4u:0u)|(s.mapObjectReturned[i]?8u:0u)|(s.mapViewAccepted[i]?16u:0u);
        slots|=uint64_t(v)<<(8*i);
        if(s.mapGuardReturned[i] && s.mapGuardStatus[i])error=s.mapGuardStatus[i];
    }
    nx6_emit(0x1f0,error,(uint64_t(unsigned(s.phase))<<32)|(cx<<8)|flags,slots);
}
