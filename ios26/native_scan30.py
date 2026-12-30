"""Restore K80's guarded coherent-scan request and expose all existing eligibility inputs."""
from pathlib import Path
from capture26 import swap

def display(text):
 text=swap(text,'gZornFbCoh, "zorn_fb_coh", 0','gZornFbCoh, "zorn_fb_coh", 1')
 text=swap(text,'#include "ZornDpuSmmu26.h"','''#include "ZornDpuSmmu26.h"
static NxCadence29::Published nxScanGate30;
extern "C" unsigned nx30ReadScanGate(uint32_t *out){return nxScanGate30.read(out);}''')
 start=text.index('\tif (permLogical) {',text.index('unsigned fbCoh = 0'))
 end=text.index('\n#endif\n#if !defined(ZORN_IOS26)',start)
 block=text[start:end]
 anchor='\n\t}'
 assert block.endswith(anchor)
 block=block[:-len(anchor)]+'''
        NxCadence29::Values gate{};
        for(unsigned i=0;i<4;i++){
            const unsigned sid=swapWord(swap,SWAP_SURFACE(i));
            gate[2+i]=sid;if(sid)++gate[0];
            if(swapWord(swap,SWAP_ENABLED(i)))gate[6]|=1u<<i;
        }
        gate[1]=swapWord(swap,SWAP_ID);gate[7]=set;gate[8]=swapWord(swap,SWAP_LAYERS_CLEARED);
        gate[9]=gZornFbCoh;gate[10]=__atomic_load_n(&zorn_direct_io_coherent,__ATOMIC_ACQUIRE);
        gate[11]=__atomic_load_n(&zorn_direct_coherent_import_fallbacks,__ATOMIC_ACQUIRE);
        gate[12]=gpuReadLease?1u:0u;gate[13]=gpuReadLease && gpuReadLease->gpu()?1u:0u;
        gate[14]=producerFence;gate[15]=fbTail;gate[16]=fbDone;
        gate[17]=fbElig;gate[18]=fbMr;gate[19]=fbTailK;gate[20]=fbPfK;
        gate[21]=__atomic_load_n(&zorn_dpu_smmu_state,__ATOMIC_ACQUIRE);
        gate[22]=__atomic_load_n(zorn_dpu_zc_stats+4,__ATOMIC_RELAXED);
        if(surfaces[0]){gate[23]=surfaces[0]->info.bytesPerRow;gate[24]=surfaces[0]->info.width;gate[25]=surfaces[0]->info.height;}
        gate[26]=__atomic_load_n(&zorn_fb_coh_skips,__ATOMIC_RELAXED);gate[27]=scanned;
        nxScanGate30.publish(gate);
'''+anchor
 return text[:start]+block+text[end:]

def cdc(d,store):
 p=d/'NX721JCdc5.inc'
 s=swap(p.read_text(),'extern "C" unsigned nx29ReadDpuInit(uint32_t *);',
   'extern "C" unsigned nx29ReadDpuInit(uint32_t *);\nextern "C" unsigned nx30ReadScanGate(uint32_t *);')
 s=swap(s,'        uint32_t state[15]{},cadence[9]{};','''        uint32_t gate[28]{};
        static unsigned gateSent;
        const unsigned gateGeneration=nx30ReadScanGate(gate);
        if(gateGeneration && gateGeneration!=gateSent){
            nx6_emit(0x238,0,(uint64_t(gateGeneration)<<32)|gate[0],(uint64_t(gate[9])<<32)|gate[10]);
            for(unsigned i=0;i<7;i++)nx6_emit(0x239+i,0,
                (uint64_t(gate[i*4])<<32)|gate[i*4+1],
                (uint64_t(gate[i*4+2])<<32)|gate[i*4+3]);
            gateSent=gateGeneration;
        }
        uint32_t state[15]{},cadence[9]{};''')
 p.write_text(s)
 store=swap(store,'(code>=0x226 && code<=0x227);','(code>=0x226 && code<=0x227) || (code>=0x238 && code<=0x23f);')
 store=swap(store,'6600+1800+832+1','6600+2400+832+1')
 return swap(store,'periodic?1800:key?512:832','periodic?2400:key?512:832')
