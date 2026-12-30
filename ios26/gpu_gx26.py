"""Trace existing K80 GX admission checks once, in their original short-circuit order."""
from capture26 import swap
from firmware26 import require

# All values are evaluated under the original startup gate. The final callback
# checks both live provider objects, both descriptors and the pinned parent.
CONDITIONS=(
    'state.stage==Stage::StoppedRetained','state.host_gpu_registers_attempted',
    'state.host_gpu_code_ready','state.host_gpu_oob_ready','state.host_gpu_mmu_ready',
    'state.direct_register_code==&code','!scache[0]','!scache[1]',
    'profile==ZornGen7GpuRegisterProfile26::DirectHostNoLlccNoLpacNoPreemptUntrustedTsb',
    'state.direct_hfi','state.direct_hfi->healthy()','state.gmu_irq->forwardAllowed()',
    '!state.smmu_domains->faulted()','state.rsc_storage->forwardAllowed()',
    'state.native_cx_maps->hostGpuStartPairIs(*state.native_direct_memory_owner,gpu,gpuResource,gmu,gmuResource)'
)


def trace_guard(text):
    begin=text.index('nativeAuthority.acquireExclusiveGpuRegisterConfiguration=[]')
    start=text.index('            const bool ready=',begin)
    end=text.index('            IORecursiveLockUnlock(state.gates.startup);',start)
    old=text[start:end]
    require(''.join(old.split())=='constboolready='+'&&'.join(CONDITIONS)+';',
            'K80 register preconditions changed')
    expr=' &&\n                '.join(f'nxGxTest({i},({v}))' for i,v in enumerate(CONDITIONS))
    new='''            uint32_t evaluated=0,passed=0;
            const auto nxGxTest=[&](unsigned i,bool ok){
                evaluated|=1u<<i;
                if(ok)passed|=1u<<i;
                return ok;
            };
            const bool ready='''+expr+''';
'''
    unlock='            IORecursiveLockUnlock(state.gates.startup);'
    pos=end+len(unlock)
    result=text[:start]+new+unlock+'''
            nx6_emit(0x1f6,ready?0:1,(uint64_t(evaluated)<<32)|passed,
                     (uint64_t(scache[0])<<32)|scache[1]);'''+text[pos:]
    require(result.count('return ready?0:kIOReturnNotReady;')==text.count('return ready?0:kIOReturnNotReady;'),
            'Refusal path changed')
    return result


def instrument(out):
    p=out/'NX721JGen7DarwinBoardOwner.cpp'
    body=trace_guard(p.read_text())
    # Record actual readback and completion, including early return paths.
    body=swap(body,'Zorn26RecordGxRegistersResult(configured);',
               '''Zorn26RecordGxRegistersResult(configured);
                    uint32_t gxReport[6]{};
                    zorn26_native_gx_registers_observation(gxReport);
                    nx6_emit(0x1f7,int(gxReport[0]),(uint64_t(gxReport[1])<<32)|gxReport[2],
                        (uint64_t(gxReport[3])<<32)|(uint64_t(gxReport[4])<<1)|(gxReport[5]?1u:0u));''')
    p.write_text('extern "C" void zorn26_native_gx_registers_observation(unsigned int (&)[6]);\n'+body)
