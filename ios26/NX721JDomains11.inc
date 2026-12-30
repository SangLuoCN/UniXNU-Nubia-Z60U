// SPDX-License-Identifier: BSD-2-Clause-Patent
// Sample in the actual worker TU, before publishing Phase::Returned. Do not
// interpret a version-dependent registry structure using the root unit ABI.
extern "C" void nx6_emit(unsigned,int,uint64_t,uint64_t);
static void nx11Domains(const ZornGen7RegistryStartupResult26 *s)
{
        const auto nx11Pair=[](uint32_t a,uint32_t b){return (uint64_t(a)<<32)|b;};
        const unsigned mask=(s->hubMetadataReturned?1u:0u)|(s->ddrMetadataReturned?2u:0u)|
              (s->coreInputsReturned?4u:0u)|(s->cxGdscProbeReturned?8u:0u)|
              (s->cxGdscProbe.native_prefix_returned?16u:0u)|(s->cxGdscCoreReturned?32u:0u)|
              (s->cxCompletionReturned?64u:0u)|(s->cxCompletion.registered?128u:0u)|
              (s->smmuPowerReturned?256u:0u)|(s->registerMappingsReturned?512u:0u);
        nx6_emit(0x1de,0,nx11Pair(mask,s->hubMetadataReturn),nx11Pair(s->ddrMetadataReturn,s->coreInputsReturn));
        nx6_emit(0x1df,int(s->registerMappingsReturn),nx11Pair(s->cxGdscCoreReturn,s->smmuPowerReturn),mask);
}
