"""Execute the exact emitted entry with mocked scheduling, sleep and ownership."""
from pathlib import Path
import subprocess
import tempfile
import gpu_start26

HERE = Path(__file__).resolve().parent


def main():
    harness = r'''
#include "NX721JGpuAdmission26.h"
#include <cassert>
#include <cstdio>
#include <cstring>
#include <vector>
using wait_result_t=int;
using thread_t=void *;
constexpr thread_t THREAD_NULL=nullptr;
constexpr int KERN_SUCCESS=0;
static bool present=true,rootPresent=true,stageResult=true;
static unsigned selected=1,rootValue=1,clocks=1,slept=0,stageCalls=0;
static int queueError=0;
static void (*pending)(void *,wait_result_t)=nullptr;
static void *pendingContext=nullptr;
static std::vector<unsigned> events;
struct IOService {
    int refs=1;
    void retain(){++refs;}
    void release(){assert(refs==2);--refs;events.push_back(7);}
};
bool PE_parse_boot_argn(const char *key,void *out,unsigned bytes){
    assert(bytes==sizeof(unsigned));
    if(!strcmp(key,"nx721j-gpu-prepare")){if(!present)return false;*static_cast<unsigned *>(out)=selected;return true;}
    if(!strcmp(key,"zorn26_root")){if(!rootPresent)return false;*static_cast<unsigned *>(out)=rootValue;return true;}
    assert(!strcmp(key,"zorn26_owned_clocks"));*static_cast<unsigned *>(out)=clocks;return true;
}
int kernel_thread_start(void (*fn)(void *,wait_result_t),void *context,thread_t *out){
    if(queueError)return queueError;
    assert(!pending);pending=fn;pendingContext=context;*out=reinterpret_cast<void *>(1);events.push_back(1);return 0;
}
void thread_deallocate(thread_t thread){assert(thread==reinterpret_cast<void *>(1));events.push_back(2);}
void IOSleep(unsigned ms){assert(ms==120000);slept=ms;events.push_back(3);}
void zorn26_boot_stage328(unsigned stage){assert(stage==0xbb || stage==0xbc);events.push_back(stage==0xbb?4:6);}
thread_t current_thread(){return reinterpret_cast<void *>(2);}
int thread_terminate(thread_t thread){assert(thread==current_thread());events.push_back(8);return 0;}
struct ZornRootPlatform26 {
    static bool stageGpuOnly(IOService &platform){assert(slept==120000 && platform.refs==2);++stageCalls;events.push_back(5);return stageResult;}
};
'''
    checks = r'''
int main(){
    IOService platform;
    present=false;assert(nx721j_gpu_platform_prepare26(&platform));assert(!pending && platform.refs==1);
    present=true;assert(!nx721j_gpu_platform_prepare26(nullptr));
    for(unsigned n:{0u,2u}){selected=n;assert(!nx721j_gpu_platform_prepare26(&platform));}
    selected=1;rootPresent=false;assert(!nx721j_gpu_platform_prepare26(&platform));rootPresent=true;
    for(unsigned n:{0u,2u}){rootValue=n;assert(!nx721j_gpu_platform_prepare26(&platform));}rootValue=1;
    for(unsigned n:{0u,2u}){clocks=n;assert(!nx721j_gpu_platform_prepare26(&platform));}
    clocks=1;assert(!pending && platform.refs==1 && !stageCalls);
    queueError=17;assert(!nx721j_gpu_platform_prepare26(&platform));assert(!pending && platform.refs==1 && !stageCalls);
    queueError=0;
    for(bool result:{true,false}){
        stageResult=result;events.clear();slept=0;const unsigned before=stageCalls;
        assert(nx721j_gpu_platform_prepare26(&platform));
        assert(pending && platform.refs==2 && !slept && stageCalls==before);
        assert((events==std::vector<unsigned>{1,2}));
        auto fn=pending;auto context=pendingContext;pending=nullptr;pendingContext=nullptr;fn(context,0);
        assert(platform.refs==1 && stageCalls==before+1);
        assert((events==std::vector<unsigned>{1,2,3,4,5,6,7,8}));
    }
}
'''
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        source = root / "deferred.cpp"
        source.write_text(harness + gpu_start26.DEFERRED_ENTRY + checks)
        binary = root / "deferred"
        subprocess.run(["xcrun", "clang++", "-std=c++17", "-Wall", "-Wextra",
                        "-Werror", "-fsanitize=address,undefined", "-I", str(HERE),
                        str(source), "-o", str(binary)], check=True)
        subprocess.run([str(binary)], check=True)
    print("PASS emitted deferred entry: admission, queue failure, retain/release, sleep-before-preparation, true/false preparation results")


if __name__ == "__main__":
    main()
