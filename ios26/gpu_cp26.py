"""Native CP diagnostics and a measured nominal OPP for each NX SKU."""
from pathlib import Path
from capture26 import swap
from firmware26 import require

CP=(
    'state.stage==Stage::StoppedRetained','state.host_cp_attempted',
    'state.host_gpu_irq_ready','state.host_gpu_registers_ready','state.host_gpu_mmu_ready','state.host_gpu_oob_ready',
    'state.direct_cp_pool==&pool','state.direct_register_code==&code',
    'profile==ZornGen7CpProfile26::InitialNoDmsBeforeAuthenticatedModeTransition',
    'state.direct_hfi','state.direct_hfi->healthy()','state.gmu_irq->forwardAllowed()',
    'state.host_gpu_irq','!state.host_gpu_irq->halted()','!state.smmu_domains->faulted()','state.rsc_storage->forwardAllowed()',
    'state.native_cx_maps->hostGpuStartPairIs(*state.native_direct_memory_owner,gpu,gpuResource,gmu,gmuResource)'
)


def row_for(b):
    # K80 r305 uses 578 MHz for composition. Use the highest NX point no
    # faster than this, preserving the actual voltage and bus constraints.
    index=next(i for i,v in enumerate(b['rows']) if v[0]<=578000000)
    row=b['rows'][index]
    require((index,row[0],row[2],row[4])==((6,578000000,128,5) if b['suffix']==0 else
            (3,575000000,60,6)), 'Unreviewed nominal GPU operating point')
    return index


def cp_guard(text):
    begin=text.index('nativeAuthority.acquireExclusiveCpInitialization=[]')
    a=text.index('            const bool ready=',begin)
    b=text.index('            IORecursiveLockUnlock(state.gates.startup);',a)
    require(''.join(text[a:b].split())=='constboolready='+'&&'.join(CP)+';',
            'CP authority conditions changed')
    expr=' &&\n                '.join(f'nxCpTest({i},({c}))' for i,c in enumerate(CP))
    unlock='            IORecursiveLockUnlock(state.gates.startup);'
    return text[:a]+'''            uint32_t evaluated=0,passed=0;
            const auto nxCpTest=[&](unsigned i,bool ok){
                evaluated|=1u<<i;
                if(ok)passed|=1u<<i;
                return ok;
            };
            const bool ready='''+expr+''';
'''+unlock+'''
            nx6_emit(0x1f8,ready?0:1,evaluated,passed);
            '''+text[b+len(unlock):]


def instrument(ref,out):
    p=out/'NX721JGen7DarwinBoardOwner.cpp'
    s=cp_guard(p.read_text())
    # These K80 snapshots are taken by the original owners. Read once on the
    # startup worker, after create() returns, with no I/O inside IRQ handling.
    s=swap(s,'Zorn26RecordCpResult(cp);', '''Zorn26RecordCpResult(cp);
                    uint32_t record[8]{};
                    zorn26_native_cp_observation(record);
                    nx6_emit(0x1f9,int(record[0]),(uint64_t(record[1])<<32)|record[2],
                             (uint64_t(record[3])<<32)|record[4]);
                    nx6_emit(0x1fa,int(record[6]),record[5],record[7]);
                    ''')
    p.write_text('extern "C" void zorn26_native_cp_observation(unsigned int (&)[8]);\n'+s)
    # Record only already-read words from the original GMU driver. Store one
    # fault marker atomically; no allocations, USB, extra MMIO or locks here.
    src=(ref/'ZornGen7GmuIrq26.cpp').read_text()
    body='''
static uint64_t nxGmuStop=0;
static void nxRecordStop(unsigned source,unsigned reason,uint32_t value) {
    uint64_t empty=0;
    __atomic_compare_exchange_n(&nxGmuStop,&empty,(uint64_t(source+1)<<56)|(uint64_t(reason)<<32)|value,
                                false,__ATOMIC_RELEASE,__ATOMIC_RELAXED);
}
extern "C" uint64_t nxGmuFirstStop(){return __atomic_load_n(&nxGmuStop,__ATOMIC_ACQUIRE);}
'''
    anchor='void ZornGen7GmuIrq26::handle(unsigned source)'
    src=swap(src,anchor,body+anchor)
    a=src.index(anchor)
    b=src.index('void ZornGen7GmuIrq26::free()',a)
    f=src[a:b]
    # Preserve each original call and its control flow, including unbraced ifs.
    chunks=f.split('stopAndMask();')
    require(len(chunks)==9,'GMU fault branches changed')
    f=chunks[0]
    for i,remaining in enumerate(chunks[1:],1):
        value='0' if i==1 else 'status'
        f+=f'{{nxRecordStop(source,{i},{value});stopAndMask();}}'+remaining
    (out/'NX721JGen7GmuIrq26.cpp').write_text(src[:a]+f+src[b:])


def runtime(text):
    text='extern "C" uint64_t nxGmuFirstStop();\n'+text
    return swap(text,'    nx6_emit(0x1e5,actual==88?0:-1,actual,','''    nx6_emit(0x1fb,0,nxGmuFirstStop(),zorn26_gmu_context_irq_snapshot());
    nx6_emit(0x1e5,actual==88?0:-1,actual,''')
