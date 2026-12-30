"""Differential check of K80 byte loads and aligned NX reads of the same GPU BO."""
from pathlib import Path
import subprocess, tempfile, sys
import gpu_validation26
from check_graphics_trace26 import evaluate

def test(ref,kernel):
    original=(ref/'ZornGen7FirmwareAssets26.cpp').read_text()
    def body(source):
        return source[source.index('static bool validateCode26'):source.index('bool ZornGen7ValidateOwnedGpuCode26')]
    src=r"""
#include <cstdint>
#include <cstddef>
#include <cstring>
#include <cassert>
#include "HoujiCpFirmwareImages.h"
enum {HCC_BYTES=64*4096,HCC_SQE_BYTES=85364,HCC_AQE_BYTES=33176,
 HCC_SQE_OFFSET=0x1000,HCC_AQE_OFFSET=0x21000,HCC_RECORD_OFFSET=0x3f000};
alignas(4096) static unsigned char data[HCC_BYTES+8];
struct NativeAdrenoMemory {
 unsigned bad=0;
 bool backed()const{return bad!=1;}
 bool quarantined()const{return bad==2;}
 bool imported()const{return bad==3;}
 bool writeCombined()const{return bad!=4;}
 bool readOnly()const{return bad==5;}
 unsigned deviceReferences()const{return bad==6?2:1;}
 const void *mapping()const{return bad==7?nullptr:data+(bad==10);}
 size_t bytes()const{return HCC_BYTES-(bad==8);}
 size_t ownedBytes()const{return HCC_BYTES-(bad==9);}
};
"""+body(original).replace('validateCode26','originalCheck')+body(gpu_validation26.optimize(original))+r"""
int main(){
 NativeAdrenoMemory bo;
 memcpy(data+HCC_SQE_OFFSET,gHoujiSqeFirmwareImage+4,HCC_SQE_BYTES-4);
 memcpy(data+HCC_AQE_OFFSET,gHoujiAqeFirmwareImage+4,HCC_AQE_BYTES-4);
 for(int conf=0;conf<=1;conf++){
    for(bo.bad=0;bo.bad<=10;bo.bad++){
        assert(validateCode26(bo,conf)==originalCheck(bo,conf));
        assert(validateCode26(bo,conf)==!bo.bad);
    }
    bo.bad=0;
    const int edges[]={8,HCC_SQE_OFFSET,HCC_SQE_OFFSET+HCC_SQE_BYTES-4,
        HCC_AQE_OFFSET,HCC_AQE_OFFSET+HCC_AQE_BYTES-4,HCC_RECORD_OFFSET,HCC_BYTES-8};
    for(auto edge:edges)for(int lane=-8;lane<8;lane++){
       const int i=edge+lane;
       data[i]^=0xa5;
       assert(validateCode26(bo,conf)==originalCheck(bo,conf));
       assert(validateCode26(bo,conf)==(conf && i>=HCC_RECORD_OFFSET));
       data[i]^=0xa5;
    }
    for(int i=0;i<HCC_BYTES;i+=997){
       data[i]^=1;
       assert(validateCode26(bo,conf)==originalCheck(bo,conf));
       assert(validateCode26(bo,conf)==(conf && i>=HCC_RECORD_OFFSET));
       data[i]^=1;
    }
 }
}
"""
    with tempfile.TemporaryDirectory() as d:
        exe=Path(d)/'test'
        subprocess.run(['xcrun','clang++','-std=c++17','-O2','-Wall','-Werror','-fsanitize=address,undefined','-fno-sanitize-recover=all','-iquote',kernel/'gen-fw-headers','-x','c++','-','-o',exe],input=src.encode(),check=True)
        subprocess.run([exe],check=True)
    row=dict(code='207',us=0,result=0,a=(69<<32)|0xef,b=7)
    code=dict(code='208',us=1,result=0,a=0x3d02020<<32,b=15)
    for bit in (0,1,2,3,7):
        assert evaluate([dict(row,a=row['a']^(1<<bit)),code])['observations']['common_liveness']=='check'
    assert evaluate([row,code])['observations']['sqe_aqe_binding']=='observed'
    assert evaluate([row,dict(code,b=7)])['observations']['sqe_aqe_binding']=='check'
    print('PASS K80 original vs NX actual arrays, 22 owner/layout cases, 750 single-byte changes, active record boundary, common fault classification')
if __name__=='__main__':test(*map(Path,sys.argv[1:]))
