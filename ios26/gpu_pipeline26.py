"""RAM24: compare a frame's source, private copy, scalar result and existing scanout alias."""
from pathlib import Path
from capture26 import swap
HERE=Path(__file__).resolve().parent

def display(text):
    code=(HERE/'NX721JPixelAudit24.h').read_text().replace('#pragma once','')
    text=swap(text,'struct RowJob {',code+'''
static NxPixelAudit24::Frame nx24Frame;
struct RowJob {''')
    text=swap(text,'		to = (uint32_t *) (job->target + (size_t) y * fRowBytes);', '''
        NxPixelAudit24::Row<RowJob> check{*job,unsigned(y),fRowBytes,fPanelWidth,fPanelHeight,nx24Frame};
'''+ '		to = (uint32_t *) (job->target + (size_t) y * fRowBytes);')
    text=swap(text,'        memcpy(target, slice.pixels, slice.bytes);', '''        memcpy(target, slice.pixels, slice.bytes);
        nx24Frame.copy(slice.pixels,target,slice.bytes);''')
    text=swap(text,'	bool wrotePixels = false;','''	bool wrotePixels = false;
    nx24Frame={};''')
    text=swap(text,'    if (!live && !logical && !scanned && wrotePixels && (target==fBase || target==fZornWcBase))', '''
    if(!live && !logical && !scanned && wrotePixels && target!=fBase &&
       fZornCheckedExtent265==uint64_t(fRowBytes)*fPanelHeight &&
       fPanelWidth==1116 && fPanelHeight==2480 && fRowBytes==4464){
        // Both aliases are already retained by the framebuffer factory.
        // Verify their physical addresses. No new map or cache policy.
        for(unsigned y=0;y<8;y++)for(unsigned x=0;x<8;x++){
            const size_t off=((2*y+1)*fPanelHeight/16)*fRowBytes+((2*x+1)*fPanelWidth/16)*4;
            if(kvtophys(uintptr_t(target)+off)!=vinfo.v_physaddr+off ||
               kvtophys(uintptr_t(fBase)+off)!=vinfo.v_physaddr+off)continue;
            ++nx24Frame.aliasChecked;
            nx24Frame.aliasMismatch+=(*reinterpret_cast<const volatile uint32_t *>(target+off)!=
                                     *reinterpret_cast<const volatile uint32_t *>(fBase+off));
        }
    }
    if (!live && !logical && !scanned && wrotePixels && (target==fBase || target==fZornWcBase))''')
    anchor='''        copied278 = outcome298.copied;'''
    text=swap(text,anchor,anchor+'''
        if(completed && copied278) {
            static unsigned serial=0;
            ++serial;
            const auto &p=nx24Frame;
            static unsigned priorSum=0,priorWhite=0;
            const bool largeChange=p.checked && (p.sourceSum>priorSum?p.sourceSum-priorSum:priorSum-p.sourceSum)>p.checked*200;
            const bool noteworthy=p.mismatch || p.sourceMoved || p.aliasMismatch || largeChange || p.sourceWhite!=priorWhite;
            if(serial<=6 || !(serial&(serial-1)) || (noteworthy && serial<=256)) {
                nx6_emit(0x212,p.mismatch?1:0,(uint64_t(serial)<<32)|p.checked,
                         (uint64_t(p.mismatch)<<32)|p.sourceMoved);
                nx6_emit(0x213,0,(uint64_t(p.sourceSum)<<32)|p.destSum,
                         (uint64_t(p.sourceWhite)<<32)|p.destWhite);
                nx6_emit(0x214,p.aliasMismatch?1:0,(uint64_t(p.aliasChecked)<<32)|p.aliasMismatch,p.transparent);
                const auto &r=outcome298.record;
                nx6_emit(0x215,0,(uint64_t(serial)<<32)|r[2],(uint64_t(r[4])<<32)|r[5]);
            }
            priorSum=p.sourceSum;priorWhite=p.sourceWhite;
        }
''')
    return text
