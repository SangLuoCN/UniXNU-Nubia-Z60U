"""Bind the live NX721J USB profile to the existing isolated USB transport."""
import json
from pathlib import Path
from firmware26 import require,sha
from capture26 import swap
import usb_route6
HERE=Path(__file__).resolve().parent
BOARD=HERE/'NX721J-USB-BOARD9.json'
def facts():
    require(sha(BOARD)=='619c30c02ae06792e620ffcb9eb55c52f96c70f7a79bf584da9252db57687a04','Unknown NX721J USB board')
    f=json.loads(BOARD.read_text())
    require(f['sampled_idle_actlr']==3 and f['sid']==0x40 and f['mask']==0 and f['smmu']==[0x15000000,0x100000] and
            f['dwc3'][0]==0xa600000 and f['phy'][0]==0x88e3000 and f['usb_actlr']==[] and
            f['tbu'][0]<=f['sid']<sum(f['tbu']) and f['iova_width']==36 and f['spi']==[0,133,4] and
            f['id1']&255==71 and f['id0']&255==107 and f['scr0']&0x40f==0x406,'Wrong DWC3 profile')
    return f
def selector():
    f=facts()
    s=usb_route6.selector()
    start=s.index('constexpr size_t ApertureBytes')
    end=s.index('struct Page {')
    s=s[:start]+f"""// Pinned NX721J live FDT and RAM8 SMMU identification
constexpr size_t ApertureBytes={f['smmu'][1]},PageBytes=4096;
constexpr uint32_t Fault=2u<<16;
constexpr uint32_t BoardId0={f['id0']},BoardId1={f['id1']},BoardId2={f['id2']};
constexpr unsigned ContextCount=BoardId1&255,GroupCount=BoardId0&255;
constexpr unsigned CpuPageBytes=16384,SmmuPageBytes=4096,OutputBits={f['iova_width']};
constexpr uint32_t IdleActlr={f['sampled_idle_actlr']};
constexpr uint16_t UsbSid={f['sid']};
constexpr uint64_t Window={f['iova_pool'][0]}ULL,WindowLimit={sum(f['iova_pool'])}ULL;
""" + s[end:]
    s=swap(s,'uint32_t originalS2cr;','uint32_t originalS2cr,originalSmr,originalActlr;')
    s=s[:s.index('inline ArmSmmu4KStatus select(')]+(HERE/'NX721JUsbSelection7.inc').read_text()+'\n'+s[s.index('inline bool samePlan('):]
    return swap(s,'before.originalS2cr != after.originalS2cr','before.originalActlr != after.originalActlr || before.originalSmr != after.originalSmr || before.originalS2cr != after.originalS2cr')
def driver(s):
    facts()
    return usb_route6.driver(s)
