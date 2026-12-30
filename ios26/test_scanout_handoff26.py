"""Host exercise of the original K80 EFI checks with NX physical and logical geometry."""
import shutil,subprocess,tempfile
from pathlib import Path
import scanout_handoff26 as h

FIXTURE=r'''
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <cassert>
using UINT64=uint64_t;using UINT32=uint32_t;using UINTN=size_t;using UINT8=uint8_t;
using BOOLEAN=bool;
#define STATIC static
#define CONST const
#define FALSE false
#define TRUE true
#define CopyMem std::memcpy
#define EFI_PAGE_SIZE 4096ull
#define EFI_PAGES_TO_SIZE(n) ((n)*EFI_PAGE_SIZE)
#define MAX_UINT64 UINT64_MAX
#define EFI_MEMORY_DESCRIPTOR_VERSION 1
#define EFI_MEMORY_RUNTIME (1ull<<63)
#define EFI_MEMORY_RP 0x2000
#define EFI_MEMORY_RO 0x20000
#define EFI_ERROR(e) ((e)!=0)
enum {EfiReservedMemoryType=0,EfiGcdMemoryTypeReserved=1};
struct EFI_MEMORY_DESCRIPTOR { UINT64 Type,PhysicalStart,VirtualStart,NumberOfPages,Attribute; };
struct EFI_GCD_MEMORY_SPACE_DESCRIPTOR { UINT64 BaseAddress,Length,GcdMemoryType,ImageHandle,DeviceHandle,Attributes; };
static EFI_GCD_MEMORY_SPACE_DESCRIPTOR space{0xe3940000,0x2b00000,1,0,0,0};
static int readSpace(UINT64 address,EFI_GCD_MEMORY_SPACE_DESCRIPTOR *out){
    assert(address==0xe4940000);*out=space;return 0;
}
struct Services {decltype(&readSpace) GetMemorySpaceDescriptor;};
Services live{readSpace},*gDS=&live;
#include "ZornScanoutWitness345.h"
int main(){
    UINT64 gop[]={0xe3940000,0,4464,1116,2480,32};
    static_assert(ZORN_SCANOUT_BYTES==12763136);
    static_assert(ZORN_SCANOUT_BYTES%16384==0 && ZORN_SCANOUT_BYTES>=4864*2622);
    static_assert(ZORN_SCANOUT_BACK+ZORN_SCANOUT_BYTES<=ZORN_SCANOUT_END);
    static_assert(ZORN_SCANOUT_FRONT+ZORN_SCANOUT_STRIDE*ZORN_SCANOUT_HEIGHT<=ZORN_SCANOUT_BACK);
    auto check=[&](){return ZornVerifyScanoutReservation(gop,0x8c0000000ull,8ull<<30);};
    assert(check()==ZornScanoutReserved);
    assert(ZornVerifyScanoutReservation(gop,0xe4100000,0x1000000)==ZornScanoutXnuOverlap);
    gop[2]=4864;assert(check()==ZornScanoutWrongGop);gop[2]=4464;
    space.DeviceHandle=1;assert(check()==ZornScanoutGcdConflict);space.DeviceHandle=0;
    space.Attributes=EFI_MEMORY_RO;assert(check()==ZornScanoutGcdConflict);space.Attributes=0;
    gDS=nullptr;assert(check()==ZornScanoutGcdUnavailable);gDS=&live;
    EFI_MEMORY_DESCRIPTOR map[]={{0,0xe3940000,0,0x2b00,0},{0,0xff000000,0,1,0}};
    auto verify=[&](){return ZornVerifyScanoutMap(map,sizeof(map),sizeof(*map),1);};
    assert(verify()==ZornScanoutReserved);
    map[1].PhysicalStart=ZORN_SCANOUT_BACK;assert(verify()==ZornScanoutEfiMapConflict);
    map[1].PhysicalStart=0xff000000;map[0].NumberOfPages=0x1001;assert(verify()==ZornScanoutEfiMapUncovered);
    map[0].NumberOfPages=0x2b00;map[0].Type=2;assert(verify()==ZornScanoutEfiMapConflict);
    uint8_t data[44]={}; ZornScanoutFirmwareStatus status{};
    assert(!zorn_scanout_decode(data,sizeof(data),&status));
    zorn_scanout_record(data,ZornScanoutReserved);
    assert(zorn_scanout_decode(data,sizeof(data),&status) && status==ZornScanoutReserved);
    assert(!zorn_scanout_decode(data,32,&status));
    for(auto &b:data){b^=1;assert(!zorn_scanout_decode(data,sizeof(data),&status));b^=1;}
    puts("PASS NX EFI witness: distinct row pitches, GCD and EFI conflicts, XNU overlap, 44 single-byte mutations");
}
'''


def run():
    chosen={}
    h.reserve(chosen)
    try:h.reserve(chosen)
    except ValueError:pass
    else:raise AssertionError('duplicate witness')
    with tempfile.TemporaryDirectory() as tmp:
        d=Path(tmp);c=d/'consumer';c.mkdir()
        for n in (h.HEADER,'ZornScanoutWitness345.h'):
            shutil.copyfile(h.DRIVER/n,d/n)
        h.stage(d,c,h.BASE/'.local-build/nx26/gpu-live-20261230/live.dtb')
        assert (d/h.HEADER).read_bytes()==(c/h.HEADER).read_bytes()
        (d/'PiDxe.h').touch();(d/'Library').mkdir();(d/'Library/DxeServicesTableLib.h').touch()
        (d/'test.cpp').write_text(FIXTURE)
        subprocess.run(['xcrun','clang++','-std=c++17','-fsanitize=address,undefined',
                        '-fno-sanitize-recover=all','-I',d,d/'test.cpp','-o',d/'test'],check=True)
        subprocess.run([d/'test'],check=True)
if __name__=='__main__':run()
