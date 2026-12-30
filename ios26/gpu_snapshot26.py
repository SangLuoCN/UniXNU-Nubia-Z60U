"""RAM23: use the K80 fast producer path with a private, complete NX source image."""
from pathlib import Path
from capture26 import swap
from firmware26 import require
HERE=Path(__file__).resolve().parent

def display(text):
    anchor='ZornDragTiming26 zornDragTiming26{};'
    code=(HERE/'NX721JFrameStats23.h').read_text().replace('#pragma once','')
    text=swap(text,anchor,anchor+'\n'+code+'''
static NxFrameStats23::Rotation nx23Rotation;
extern "C" void nx23ReadFrames(uint32_t *out){
    static NxFrameStats23::Drag<ZornDragTiming26> consumer{};
    (void)consumer.snapshot(zornDragTiming26,out);
    out[6]=__atomic_load_n(&nx23Rotation.checked,__ATOMIC_RELAXED);
    out[7]=__atomic_load_n(&nx23Rotation.alternating,__ATOMIC_RELAXED);
    out[8]=__atomic_load_n(&nx23Rotation.snapshots,__ATOMIC_RELAXED);
    out[9]=__atomic_load_n(&nx23Rotation.repeat,__ATOMIC_RELAXED);
}''')
    text=swap(text,'static constexpr size_t ZornScaledStageBytes407 = ZornScaledStageTrace408::Capacity;', '''static constexpr size_t ZornScaledStageBytes407 = 16u * 1024 * 1024;
static_assert(ZornScaledStageBytes407 >= 5120u * 2622);''')
    text=swap(text,'gScaledStage408, "fb_stage_scaled", 0','gScaledStage408, "fb_stage_scaled", 1')
    text=swap(text,'    if (permLogical && wrotePixels && !scanned && gpuReadLease)', '''    if (!live && !logical && !scanned && wrotePixels && (target==fBase || target==fZornWcBase))
        nx23Rotation.note(target,fZornCheckedExtent265,fRowBytes,fPanelWidth,fPanelHeight,
                          __atomic_load_n(&zorn_touch_epoch,__ATOMIC_ACQUIRE),stagedFrame);
    if (permLogical && wrotePixels && !scanned && gpuReadLease)''')
    return text

def stage(d):
    p=d/'NX721JCdc5.inc'
    text=swap(p.read_text(),'extern "C" void nx5_cdc_tick(','''extern "C" void nx23ReadFrames(uint32_t *);
extern "C" void nx5_cdc_tick(''')
    text=swap(text,'        nxUsbPush(0x205,0,swaps,writes);','''        nxUsbPush(0x205,0,swaps,writes);
        uint32_t metrics[10]{};
        nx23ReadFrames(metrics);
        if(metrics[0] || metrics[5]){
            nxUsbPush(0x20f,int(metrics[5]),(uint64_t(metrics[0])<<32)|metrics[1],
                      (uint64_t(metrics[2])<<32)|metrics[3]);
            nxUsbPush(0x210,0,metrics[0],metrics[4]);
        }
        nxUsbPush(0x211,0,(uint64_t(metrics[6])<<32)|metrics[7],
                  (uint64_t(metrics[8])<<32)|metrics[9]);''')
    p.write_text(text)
