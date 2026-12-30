"""Exercise the emitted root-owner reuse and real XNU built-in argument parsing."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import struct
import subprocess
import tempfile

import gpu_start26
import package26

HERE = Path(__file__).resolve().parent
BASE = HERE.parents[2]


def builtin_arguments(kernel):
    blob = kernel.read_bytes()
    output = subprocess.check_output(['xcrun', 'nm', '-n', str(kernel)], text=True)
    address, = [int(row.split()[0], 16) for row in output.splitlines()
                if row.split()[-1:] == ['_PE_builtin_boot_args']]
    offset = 32
    for _ in range(struct.unpack_from('<I', blob, 16)[0]):
        cmd, size = struct.unpack_from('<II', blob, offset)
        if cmd == 0x19:
            vmaddr, _, fileoff, filesize = struct.unpack_from('<QQQQ', blob, offset + 24)
            if vmaddr <= address < vmaddr + filesize:
                start = fileoff + address - vmaddr
                return blob[start:start + 2048].split(b'\0', 1)[0].decode('ascii')
        offset += size
    raise ValueError('Built-in boot arguments are not file-backed')


def test_parser(kernel):
    path = BASE / '.local-build/nx26/kernel/xnu-src/pexpert/gen/bootargs.c'
    source = path.read_text()
    parser = source[source.index('static boolean_t\nPE_parse_boot_argn_internal('):
                    source.index('boolean_t\nPE_boot_arg_uint64_eq(')]
    helpers = source[source.index('static boolean_t\nisargsep(char c)'):
                     source.index('boolean_t\nPE_imgsrc_mount_supported()')]
    builtin = builtin_arguments(kernel)
    assert 'zorn26_root=1' in builtin
    parser, count = re.subn(r'__attribute__\(\(weak\)\) char PE_builtin_boot_args\[\] = "[^"\n]*";',
                           lambda _: 'char PE_builtin_boot_args[] = ' + json.dumps(builtin) + ';', parser)
    assert count == 1
    prefix = r'''
#include <stdint.h>
#include <string.h>
typedef int boolean_t;
#define TRUE 1
#define FALSE 0
#define NUM 0
#define STR 1
typedef boolean_t (*argsep_func_t)(char);
static boolean_t isargsep(char);
static boolean_t israngesep(char);
static int argstrcpy2(char *,char *,unsigned);
static int argnumcpy(long long,void *,unsigned);
static int getval(char *,long long *,argsep_func_t,boolean_t);
struct i24 {int32_t i24:24;int32_t _pad:8;};
static char command[2048];
char *PE_boot_args(void){return command;}
void test_command(const char *s){strlcpy(command,s,sizeof(command));}
'''
    checks = r'''
#include <cassert>
#include <string>
#include "NX721JGpuAdmission26.h"
extern "C" int PE_parse_boot_argn(const char *,void *,int);
extern "C" void test_command(const char *);
static bool admitted(const char *s){
    test_command(s);unsigned requested=0,root=0,clocks=0;
    PE_parse_boot_argn("nx721j-gpu-prepare",&requested,sizeof(requested));
    PE_parse_boot_argn("zorn26_root",&root,sizeof(root));
    PE_parse_boot_argn("zorn26_owned_clocks",&clocks,sizeof(clocks));
    return nx721jGpuPreparationSelected(requested,root,clocks);
}
int main(){
    const std::string args=PAYLOAD_ARGS;
    assert(admitted(args.c_str()));
    assert(!admitted(("zorn26_root=0 "+args).c_str()));
    assert(!admitted(("zorn26_root=2 "+args).c_str()));
    assert(!admitted(("zorn26_root=invalid "+args).c_str()));
    assert(admitted(("zorn26_root=1 "+args).c_str()));
    assert(!admitted((args+" zorn26_owned_clocks=0").c_str()));
    assert(!admitted((args+" nx721j-gpu-prepare=0").c_str()));
    assert(!admitted("rootdev=md0"));
}
'''.replace('PAYLOAD_ARGS', json.dumps(package26.boot_args(True, True, True)))
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        (tmp/'bootargs.c').write_text(prefix + parser + helpers)
        (tmp/'test.cpp').write_text(checks)
        subprocess.run(['xcrun', 'clang', '-std=c17', '-fsanitize=address,undefined',
                        '-c', str(tmp/'bootargs.c'), '-o', str(tmp/'bootargs.o')], check=True)
        subprocess.run(['xcrun', 'clang++', '-std=c++17', '-fsanitize=address,undefined',
                        '-I', str(HERE), str(tmp/'test.cpp'), str(tmp/'bootargs.o'),
                        '-o', str(tmp/'test')], check=True)
        subprocess.run([str(tmp/'test')], check=True)
    return dict(kernel_sha256=hashlib.sha256(kernel.read_bytes()).hexdigest(),
                xnu_parser_sha256=hashlib.sha256(source.encode()).hexdigest(),
                builtin_root_required=True, actual_payload_selectors_accepted=True,
                explicit_disable_and_invalid_values_rejected=True)


def test_owner():
    harness = r'''
#include <cassert>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include "NX721JGpuAdmission26.h"
static unsigned requested=1,nativeRoot=1,clocks=1;
static bool preemption=true,interrupt=false,interruptsEnabled=true,signedRoot=true;
static bool metadata=true,missingNode=false;
static unsigned submissions=0;
bool PE_parse_boot_argn(const char *key,void *out,unsigned bytes){
    assert(bytes==sizeof(unsigned));unsigned v;
    if(!strcmp(key,"nx721j-gpu-prepare"))v=requested;
    else if(!strcmp(key,"zorn26_root"))v=nativeRoot;
    else {assert(!strcmp(key,"zorn26_owned_clocks"));v=clocks;}
    *static_cast<unsigned *>(out)=v;return true;
}
bool preemption_enabled(){return preemption;}
bool ml_at_interrupt_context(){return interrupt;}
bool ml_get_interrupts_enabled(){return interruptsEnabled;}
bool zorn26_signed_root_selected(){return signedRoot;}
struct IOService {static IOService *getPlatform();};
struct IODTPlatformExpert:IOService {};
static IODTPlatformExpert platform,otherPlatform;
IOService *IOService::getPlatform(){return &platform;}
#define OSDynamicCast(type,value) (static_cast<type *>(value))
constexpr int gIODTPlane=0;
struct IORegistryEntry;
struct Entry {
    IORegistryEntry *value;
    explicit operator bool() const {return value!=nullptr;}
    IORegistryEntry *get() const{return value;}
    IORegistryEntry &operator*() const{return *value;}
};
struct IORegistryEntry {
    static Entry fromPath(const char *,int,void * = nullptr,void * = nullptr,IORegistryEntry * = nullptr);
};
static IORegistryEntry root,chosen,device,otherRoot;
Entry IORegistryEntry::fromPath(const char *path,int,void *,void *,IORegistryEntry *parent){
    if(!strcmp(path,"/"))return {&root};
    assert(parent==&root);
    if(!strcmp(path,"chosen"))return {&chosen};
    return {missingNode?nullptr:&device};
}
namespace ZornRootWindow26 {
constexpr uint8_t NativeCompatible[]={1},ImageSha256[]={2},WindowBytes[]={3};
}
bool property(IORegistryEntry &,const char *,const uint8_t *,size_t){return metadata;}
struct ZornRootPlatform26 {
    IOService *platform_=&platform;
    IORegistryEntry *root_=&root;
    void *creator_=this;
    bool rootInputsStaged_=true,attempted=false,queueResult=true;
    bool stageGpuBoard(){++submissions;if(attempted)return false;attempted=true;return queueResult;}
    static bool stageGpuOnly(IOService &);
};
static ZornRootPlatform26 owner;
static ZornRootPlatform26 *retainedRootPlatform=&owner;
'''
    checks = r'''
int main(){
    auto refused=[](){unsigned n=submissions;assert(!ZornRootPlatform26::stageGpuOnly(platform));
        assert(submissions==n && retainedRootPlatform==&owner);};
    retainedRootPlatform=nullptr;assert(!ZornRootPlatform26::stageGpuOnly(platform));retainedRootPlatform=&owner;
    owner.rootInputsStaged_=false;refused();owner.rootInputsStaged_=true;
    owner.creator_=nullptr;refused();owner.creator_=&owner;
    owner.platform_=&otherPlatform;refused();owner.platform_=&platform;
    owner.root_=&otherRoot;refused();owner.root_=&root;
    preemption=false;refused();preemption=true;
    interrupt=true;refused();interrupt=false;
    interruptsEnabled=false;refused();interruptsEnabled=true;
    signedRoot=false;refused();signedRoot=true;
    metadata=false;refused();metadata=true;
    missingNode=true;refused();missingNode=false;
    requested=0;refused();requested=1;
    nativeRoot=0;refused();nativeRoot=1;
    clocks=0;refused();clocks=1;
    assert(!ZornRootPlatform26::stageGpuOnly(otherPlatform));assert(submissions==0);
    assert(ZornRootPlatform26::stageGpuOnly(platform));assert(submissions==1);
    assert(retainedRootPlatform==&owner && owner.creator_==&owner && owner.rootInputsStaged_);
    assert(!ZornRootPlatform26::stageGpuOnly(platform));assert(submissions==2);
    owner.attempted=false;owner.queueResult=false;
    assert(!ZornRootPlatform26::stageGpuOnly(platform));assert(submissions==3);
}
'''
    emitted = gpu_start26.ROOT_OWNER_ENTRY.replace('#include <IOKit/IOLib.h>', '')
    emitted = emitted.replace('NX_SOURCE_DIGEST', ','.join(str(x) for x in bytes.fromhex(gpu_start26.LIVE_SHA)))
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        (tmp/'test.cpp').write_text(harness + emitted + checks)
        subprocess.run(['xcrun', 'clang++', '-std=c++17', '-Wall', '-Wextra', '-Werror',
                        '-fsanitize=address,undefined', '-I', str(HERE), str(tmp/'test.cpp'),
                        '-o', str(tmp/'test')], check=True)
        subprocess.run([str(tmp/'test')], check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--kernel', type=Path, default=BASE/'.local-build/nx26/r10-migration1/iphone-display1/build2/progress/linked/kernel.macho')
    parser.add_argument('--receipt', type=Path)
    args = parser.parse_args()
    test_owner()
    result = test_parser(args.kernel.resolve())
    result.update(emitted_owner_entry_executed=True, unstaged_or_wrong_owner_rejected=True,
                  sanitizer='address,undefined', device_access=False)
    if args.receipt:
        args.receipt.write_text(json.dumps(result, indent=2)+'\n')
    print('PASS real XNU parser with linked built-ins; emitted staged-owner reuse, context/identity refusal and worker failure propagation')


if __name__ == '__main__':
    main()
