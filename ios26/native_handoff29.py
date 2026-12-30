"""NX inherited-refresh handoff using K80's existing legal modes and full transaction observations."""
from pathlib import Path
from capture26 import swap
HERE=Path(__file__).resolve().parent

def period(kernel):
 text=(kernel/'nx-board-include/ZornK80AutorefreshPeriod347.h').read_text()
 text=swap(text,'(from == Manual && (to == Inherited || to == Comparison))',
                 '(from == Manual && (to == Inherited || liveConfig(to)))')
 text=swap(text,'(to == Manual && (from == Inherited || from == Comparison))',
                 '(to == Manual && (from == Inherited || liveConfig(from)))')
 return text

def scene(text):
 code=(HERE/'NX721JCadence29.h').read_text()
 text=swap(text,'extern "C" volatile uint32_t zorn_dpu_qseed_state = 0;',code+'''
static NxCadence29::Published nxHandoff29;
extern "C" unsigned nx29ReadHandoff(uint32_t *out){return nxHandoff29.read(out);}
static void nx29Publish(const NxCadence29::Values &v){nxHandoff29.publish(v);}
extern "C" volatile uint32_t zorn_dpu_qseed_state = 0;''')
 # The ordinary route is the operative path; the separate optical trial
 # remains refused because its front mapping is native-only on NX.
 text=swap(text,'        uint32_t admission = QA::Waiting;','''        uint32_t admission = QA::Waiting;
        uint32_t nativeInherited=P::Inherited;''')
 anchor='                namespace C = ZornDpuCommandTransfer339;'
 at=text.index(anchor,text.index('        auto native ='))
 text=text[:at]+text[at:].replace(anchor,anchor+'''
                if(!NxCadence29::capture(port,nativeInherited,nx29Publish)){
                    __atomic_store_n(&zorn_dpu_qseed_state,14u,__ATOMIC_RELEASE);return false;
                }''',1)
 text=swap(text,'const auto toManual = P::change(port, P::Inherited, P::Manual, true);',
    'const auto toManual = NxCadence29::change(port,nativeInherited,P::Manual,true,nx29Publish);')
 text=swap(text,'P::change(port, P::Manual, P::Inherited, true).state == P::State::Applied',
    'NxCadence29::change(port,P::Manual,nativeInherited,true,nx29Publish).state == P::State::Applied')
 # A restored logical back target keeps its corresponding geometry.
 # Do not substitute an invented inherited period into result metadata.
 text=swap(text,'            out[R::FinalConfig] = P::Inherited;','            out[R::FinalConfig] = nativeInherited;')
 return text

def cdc(d):
 p=d/'NX721JCdc5.inc';s=p.read_text()
 s=swap(s,'extern "C" bool nx28ReadCadence(uint32_t *);',
  '''extern "C" bool nx28ReadCadence(uint32_t *);
extern "C" unsigned nx29ReadHandoff(uint32_t *);
extern "C" unsigned nx29ReadDpuInit(uint32_t *);''')
 s=swap(s,'        uint32_t state[15]{},cadence[9]{};', '''        uint32_t handoff[28]{};
        static unsigned handoffSent;
        const unsigned generation=nx29ReadHandoff(handoff);
        if(generation && generation!=handoffSent){
            nx6_emit(0x228,0,(uint64_t(generation)<<32)|handoff[0],(uint64_t(handoff[3])<<32)|handoff[4]);
            for(unsigned i=0;i<7;i++)nx6_emit(0x229+i,0,
                (uint64_t(handoff[i*4])<<32)|handoff[i*4+1],
                (uint64_t(handoff[i*4+2])<<32)|handoff[i*4+3]);
            handoffSent=generation;
        }
        uint32_t dpu[28]{};
        static unsigned dpuSent;
        const unsigned dpuGeneration=nx29ReadDpuInit(dpu);
        if(dpuGeneration && dpuGeneration!=dpuSent){
            nx6_emit(0x230,0,(uint64_t(dpuGeneration)<<32)|dpu[0],dpu[23]);
            for(unsigned i=0;i<7;i++)nx6_emit(0x231+i,0,
                (uint64_t(dpu[i*4])<<32)|dpu[i*4+1],
                (uint64_t(dpu[i*4+2])<<32)|dpu[i*4+3]);
            dpuSent=dpuGeneration;
        }
        uint32_t state[15]{},cadence[9]{};''')
 p.write_text(s)

def smmu(text):
 code=(HERE/'NX721JCadence29.h').read_text()
 text=swap(text,'namespace ZornDpuSmmu26 {',code+'''
static NxCadence29::Published nxDpuRecord29;
static NxCadence29::Values nxDpuValues29{};
static uint32_t nxDpuObserve29(unsigned field,uint32_t value){
    nxDpuValues29[field]=value;
    nxDpuValues29[23]|=1u<<field;
    nxDpuRecord29.publish(nxDpuValues29);
    return value;
}
extern "C" unsigned nx29ReadDpuInit(uint32_t *out){return nxDpuRecord29.read(out);}
namespace ZornDpuSmmu26 {''')
 for old,new in [
  ('const uint32_t id0 = rd32(smmu, 0x20u);','const uint32_t id0 = nxDpuObserve29(1,rd32(smmu, 0x20u));'),
  ('const uint32_t id1 = rd32(smmu, 0x24u);','const uint32_t id1 = nxDpuObserve29(2,rd32(smmu, 0x24u));'),
  ('const uint32_t id2 = rd32(smmu, 0x28u);','const uint32_t id2 = nxDpuObserve29(3,rd32(smmu, 0x28u));'),
  ('rd32(smmu, 0x800u + kDpuSlot * 4u) != kDpuExpectedSmr','nxDpuObserve29(6,rd32(smmu, 0x800u + kDpuSlot * 4u)) != kDpuExpectedSmr'),
  ('rd32(smmu, 0xc00u + kDpuSlot * 4u) != kDpuBank','nxDpuObserve29(7,rd32(smmu, 0xc00u + kDpuSlot * 4u)) != kDpuBank'),
  ('rd32(smmu, 0x1800u + kDpuBank * 4u) & 1u','nxDpuObserve29(8,rd32(smmu, 0x1800u + kDpuBank * 4u)) & 1u'),
  ('const uint32_t oldSctlr = rd32(cb, 0x00u);','const uint32_t oldSctlr = nxDpuObserve29(9,rd32(cb, 0x00u));'),
  ('oldSctlr != 0xe0u || (rd32(cb, 0x58u) & kDpuFaults)','oldSctlr != 0xe0u || (nxDpuObserve29(10,rd32(cb, 0x58u)) & kDpuFaults)'),
  ('if (rd32(cb, 0x20u) != uint32_t(rootPa)','if (nxDpuObserve29(13,rd32(cb, 0x20u)) != uint32_t(rootPa)'),
  ('rd32(cb, 0x24u) != uint32_t(rootPa >> 32)','nxDpuObserve29(14,rd32(cb, 0x24u)) != uint32_t(rootPa >> 32)'),
  ('rd32(cb, 0x30u) != (32u | (1u << 23))','nxDpuObserve29(15,rd32(cb, 0x30u)) != (32u | (1u << 23))'),
  ('const uint32_t newSctlr = rd32(cb, 0x00u);','const uint32_t newSctlr = nxDpuObserve29(11,rd32(cb, 0x00u));'),
  ('const uint32_t fsr = rd32(cb, 0x58u);','const uint32_t fsr = nxDpuObserve29(12,rd32(cb, 0x58u));')
 ]:text=swap(text,old,new)
 # Phase and expected identity are scalar facts. All register values above
 # come from the original reads; no extra MMIO reads or writes are added.
 text=swap(text,'    const uint32_t id0 = nxDpuObserve29', '''    nxDpuValues29[0]=1;nxDpuValues29[4]=kDpuSlot;nxDpuValues29[5]=kDpuBank;
    const uint32_t id0 = nxDpuObserve29''')
 text=swap(text,'    const uint32_t oldSctlr = nxDpuObserve29','    nxDpuValues29[0]=2;\n    const uint32_t oldSctlr = nxDpuObserve29')
 text=swap(text,'    const uint32_t newSctlr = nxDpuObserve29','    nxDpuValues29[0]=3;\n    const uint32_t newSctlr = nxDpuObserve29')
 return text
