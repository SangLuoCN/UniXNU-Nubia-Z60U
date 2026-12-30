"""Keep the K80 SQE/AQE checks, using aligned loads for NX write-combined RAM."""
from capture26 import swap
from firmware26 import require

# Both images omit the four-byte header. The AQE payload ends on a half-word
# of the last 64-bit load. Compare its following zero padding separately.
CHECK=r'''
    using NxWord = uint64_t __attribute__((__may_alias__));
    static_assert(HCC_SQE_OFFSET%8==0 && HCC_AQE_OFFSET%8==0 &&
                  HCC_RECORD_OFFSET%8==0 && HCC_BYTES%8==0 &&
                  HCC_SQE_OFFSET+HCC_SQE_BYTES-4<=HCC_AQE_OFFSET &&
                  HCC_AQE_OFFSET+HCC_AQE_BYTES-4<=HCC_RECORD_OFFSET &&
                  HCC_RECORD_OFFSET<=HCC_BYTES,"GPU firmware layout");
    const auto *bytes=static_cast<const volatile uint8_t *>(bo.mapping());
    if(reinterpret_cast<uintptr_t>(bytes)&7u)return false;
    const size_t end=configured?HCC_RECORD_OFFSET:HCC_BYTES;
    for(size_t i=0;i<end;i+=8){
        uint64_t expected=0;
        if(i>=HCC_SQE_OFFSET && i<HCC_SQE_OFFSET+HCC_SQE_BYTES-4){
            const size_t pos=i-HCC_SQE_OFFSET+4;
            const size_t left=HCC_SQE_BYTES-pos;
            __builtin_memcpy(&expected,gHoujiSqeFirmwareImage+pos,left<8?left:8);
        }else if(i>=HCC_AQE_OFFSET && i<HCC_AQE_OFFSET+HCC_AQE_BYTES-4){
            const size_t pos=i-HCC_AQE_OFFSET+4;
            const size_t left=HCC_AQE_BYTES-pos;
            __builtin_memcpy(&expected,gHoujiAqeFirmwareImage+pos,left<8?left:8);
        }
        if(*reinterpret_cast<const volatile NxWord *>(bytes+i)!=expected)return false;
    }
    return true;
'''

def optimize(text):
    a=text.index('    const auto *bytes=',text.index('static bool validateCode26'))
    b=text.index('\n}',a)
    old=text[a:b]
    require(old.count('bytes[i]!=expected')==1 and 'if(configured && i>=HCC_RECORD_OFFSET)continue;' in old and
            'sizeof(gHoujiSqeFirmwareImage)-4' in old and 'sizeof(gHoujiAqeFirmwareImage)-4' in old,
            'K80 firmware layout changed')
    return text[:a]+CHECK+text[b:]

def instrument(ref,out):
    p=out/'NX721JGen7DarwinBoardOwner.cpp'
    s=p.read_text()
    anchor='                    const auto code=s.native_direct_memory_owner->bindHostGpuCode();'
    s=swap(s,anchor,'''                    // Read-only software state from the same owners. Do not poll MMIO,
                    // re-enter transport, or relax any of the original predicates.
                    const auto nx19State=[&](unsigned phase,int result){
                        unsigned bits=(!domain.faulted()?1u:0u) |
                            (s.gmu_irq && s.gmu_irq->forwardAllowed()?2u:0u) |
                            (s.direct_hfi && !s.direct_hfi->halted()?4u:0u) |
                            (s.rsc_storage && s.rsc_storage->forwardAllowed()?8u:0u) |
                            (s.host_gpu_irq && !s.host_gpu_irq->halted()?16u:0u) |
                            (s.stage==Stage::CpuReady?32u:0u) |
                            (IORecursiveLockHaveLock(s.gates.startup)?64u:0u) |
                            (s.direct_hfi && s.direct_hfi->healthy()?128u:0u);
                        unsigned flags=(s.host_gpu_mmu_ready?1u:0u) | (s.host_gpu_oob_ready?2u:0u) |
                            (s.host_gpu_code_ready?4u:0u) | (s.host_gpu_registers_ready?8u:0u) |
                            (s.host_gpu_irq_ready?16u:0u) | (s.host_cp_init_idle?32u:0u) |
                            (s.host_zap_authenticated?64u:0u) | (s.host_bootstrap_ready?128u:0u);
                        nx6_emit(0x207,result,(uint64_t(phase)<<32)|bits,flags);
                    };
                    nx19State(67,0);
'''+anchor)
    s=swap(s,'Zorn26RecordCodeBindResult(code);','''Zorn26RecordCodeBindResult(code);
                    unsigned bind[4]{};
                    zorn26_native_code_bind_observation(bind);
                    nx6_emit(0x208,int(bind[0]),(uint64_t(bind[1])<<32)|bind[2],bind[3]);
                    ''')
    for phase,var in [(69,'code'),(71,'configured'),(73,'irq'),(75,'cp'),(77,'zap'),(79,'complete'),(81,'attached')]:
        line=f'nx6_emit(0x1f3,int({var}),{phase},0);'
        s=swap(s,line,f'nx19State({phase},int({var}));'+line)
    p.write_text('extern "C" void zorn26_native_code_bind_observation(unsigned (&)[4]);\n'+s)
    unit=ref/'ZornGen7FirmwareAssets26.cpp'
    (out/'NX721JGen7FirmwareAssets26.cpp').write_text(optimize(unit.read_text()))
