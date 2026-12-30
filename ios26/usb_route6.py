"""Specialize K80's dynamic APPs SMMU allocation checks for one DWC3 SID."""
from pathlib import Path
from capture26 import swap
from firmware26 import require
HERE=Path(__file__).resolve().parent
REF=HERE.parents[1]/'UniXNU-zorn/native/display'

def selector():
    lease=(REF/'ZornFt3683AppsSmmuLease.h').read_text()
    dma=(REF/'ZornFt3683DmaMemory.h').read_text()
    s=lease[lease.index('struct Domain {'):lease.index('enum class Phase')]
    s=swap(s,'Domain domains[2];','Domain domains[1];')
    s=swap(s,'for (const auto sid : ZornFt3683GpiRoute::StreamIds)','for (const auto sid : UsbStreamIds)')
    s=swap(s,'uint16_t(ZornFt3683GpiRoute::StreamIds[slots])','UsbStreamIds[0]')
    for var in ('slots','selected'):
        s=swap(s,var+' < 2',var+' < 1')
        s=swap(s,var+' != 2',var+' != 1')
    s=swap(s,'i < 2; ++i','i < 1; ++i')
    s=s.replace('ZornFt3683DmaMemory::Page','Page').replace('using namespace ZornFt3683DmaMemory;','')
    require('ZornFt3683' not in s and 'domains[2]' not in s,'K80 selection drift')
    return """// SPDX-License-Identifier: BSD-2-Clause-Patent
// Generated from UniXNU-zorn native/display/ZornFt3683AppsSmmuLease.h
// and ZornFt3683DmaMemory.h, for the 71-bank NX721J APPs SMMU.
#pragma once
#include "ArmSmmu4KMmio.h"
#include "ArmSmmu4KAudit.h"
#include "ArmSmmu4KStreams.h"
namespace NxUsb6 {
constexpr size_t ApertureBytes=0x100000, PageBytes=4096;
constexpr uint32_t Fault=2u<<16;
constexpr unsigned ContextCount=71,CpuPageBytes=16384,SmmuPageBytes=4096;
constexpr uint16_t UsbStreamIds[]={0x40};
""" + dma[dma.index('struct Page {'):dma.index('struct Mapping {')] + dma[dma.index('inline bool valid('):dma.index('inline bool distinct(')] + s+'}\n'

def driver(s):
    # Reuse the K80 clocks/PHY/reset and descriptors, change the DMA
    # publication point only. No terminal or arbitrary receive buffers.
    s=swap(s,'extern void nx5_cdc_tick(unsigned,unsigned,unsigned);',
        'extern void nx5_cdc_tick(unsigned,unsigned,unsigned);')
    s=swap(s,'extern int zorn26_cdc_dma_allocate(','''extern int nx6_usb_bus(vm_offset_t,uint64_t,unsigned,uint64_t *);
extern int nx6_usb_dma_ok(void);
extern void nx6_emit(unsigned,int,uint64_t,uint64_t);
extern int zorn26_cdc_dma_allocate(''')
    s=swap(s,'    uint64_t pa;','    uint64_t pa, bus;')
    s=swap(s,'    if (ep>=6 || u.busy[ep] || buf>DMA_SIZE || length>DMA_SIZE-buf) {',
        '''    if (ep>=6 || u.busy[ep] || buf>=0x3000 || length>0x3000-buf ||
        (ep==0 && buf+length>0x2000) || !nx6_usb_dma_ok()) {''')
    s=swap(s,'uint64_t p=u.pa+buf,t=u.pa+off;','uint64_t p=u.bus+buf,t=u.bus+off;')
    a=s.index('    sync_dma(0,DMA_SIZE);')
    b=s.index('    wr(GEVNTSIZ,',a)
    s=s[:a]+'''    if (!nx6_usb_bus(u.dma,u.pa,DMA_SIZE,&u.bus) || !nx6_usb_dma_ok()) {
        restore_refs(tcsr);
        restore_clocks(gcc);
        return 17;
    }
    sync_dma(0,0x3000);
    wr(GEVNTADRLO,(uint32_t)u.bus);wr(GEVNTADRHI,(uint32_t)(u.bus>>32));
    if (rd(GEVNTADRHI)!=(uint32_t)(u.bus>>32) || rd(GEVNTADRLO)!=(uint32_t)u.bus) {
        fail("event address readback");return 10;
    }
'''+s[b:]
    s=swap(s,'            poll_events();','''            if (!nx6_usb_dma_ok()) { fail("USB context fault");cdc_owner_leave230();break; }
            poll_events();''')
    s=swap(s,'    uint64_t deadline, next_frame=0;','''    nx6_emit(0x1a8,u.failed?1:0,rd(DSTS),rd(DCTL));
    uint64_t deadline, next_frame=0, next_observation=0;
    unsigned observed_setups=0;''')
    s=swap(s,'            if(failed)break;', '''            if (next && mach_absolute_time()>=next_observation) {
                if (u.setups!=observed_setups || !u.dtr) {
                    nx6_emit(0x1a9,failed?1:0,((uint64_t)u.events<<32)|u.setups,
                        ((uint64_t)u.frame_count<<32)|u.completed);
                    observed_setups=u.setups;
                }
                clock_interval_to_deadline(10,NSEC_PER_SEC,&next_observation);
            }
            if(failed)break;''')
    return s
