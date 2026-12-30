"""Execute the emitted board policy on a simulated clock, without SMC/device IO."""

import subprocess
import sys
import tempfile
from pathlib import Path

import timeout26


def test(ref):
    text = timeout26.source(ref)
    text = "\n".join(line for line in text.splitlines() if not line.startswith("#include"))
    a = text.index("static struct RawSmc wdt(")
    b = text.index("static bool string_property(", a)
    text = text[:a] + r'''
static struct RawSmc wdt(uint32_t function,uint32_t arg1,uint32_t arg2) {
    if (function==0x86000008u) { assert(arg1==45000 && arg2==55000); ++programs; }
    if (function==0x86000007u) ++pets;
    return (struct RawSmc){fail_wdt,1,0};
}
void zorn26_reset_prearmed_recovery(void) { ++resets; longjmp(escape,1); }
''' + text[b:]
    preamble = r'''
#include <assert.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <string.h>
#include <setjmp.h>
typedef int DTEntry;
typedef int wait_result_t;
typedef int thread_t;
typedef int kern_return_t;
#define THREAD_NULL 0
#define KERN_SUCCESS 0
#define kSuccess 0
static jmp_buf escape;
static uint64_t clock_ticks=19200000, clock_hz=19200000, stop_ticks, terminal_deadline;
static unsigned pets,programs,resets,fail_wdt;
static int disk=1,seconds=0,enabled=0,watchdog=1,prearmed=1,signed_root=1,ramdisk=0;
static void (*worker)(void *,wait_result_t);
static uint64_t counter(const char *reg) {return !strcmp(reg,"CNTFRQ_EL0")?clock_hz:clock_ticks;}
#define __builtin_arm_rsr64(name) counter(name)
void IOSleep(unsigned int ms) {
    clock_ticks += clock_hz*ms/1000;
    if (stop_ticks && clock_ticks>=stop_ticks) longjmp(escape,2);
}
static bool PE_parse_boot_argn(const char *name,void *out,unsigned size) {
    assert(size==sizeof(int)); int v;
    if (!strcmp(name,"zorn26_platform_trial")) v=enabled;
    else if (!strcmp(name,"zorn26_installed_root_trial")) v=disk;
    else if (!strcmp(name,"zorn26_root")) v=1;
    else if (!strcmp(name,"zorn_wdt")) v=watchdog;
    else if (!strcmp(name,"zorn26_prearmed_recovery")) v=prearmed;
    else if (!strcmp(name,"zorn26_trial_seconds")) v=seconds;
    else return false;
    memcpy(out,&v,size); return true;
}
static int SecureDTLookupEntry(int unused,const char *path,DTEntry *entry) {
    (void)unused; *entry=!strcmp(path,"/")?1:!strcmp(path,"/chosen")?2:3; return kSuccess;
}
static int SecureDTGetProperty(DTEntry entry,const char *name,const void **out,unsigned *size) {
    static const char compat[]="zte,nx721j\0qcom,sm8650";
    static const char smc[]="smc";
    if (entry==1 && !strcmp(name,"compatible")) {*out=compat; *size=sizeof(compat);return 0;}
    if (entry==2 && !strcmp(name,"psci-method")) {*out=smc; *size=sizeof(smc);return 0;}
    return entry==3 && ramdisk?0:-1;
}
static bool zorn26_signed_root_selected(void) {return signed_root;}
static void zorn26_platform_terminal_init(uint64_t deadline) {terminal_deadline=deadline;}
static int kernel_thread_start(void (*fn)(void *,wait_result_t),void *context,thread_t *thread) {
    assert(!context); worker=fn; *thread=1;return KERN_SUCCESS;
}
static void thread_deallocate(thread_t t) {assert(t==1);}
'''
    tests = r'''
static void fresh(int duration) {
    attempted=recovery_ready=0; unlimited_session=false; seconds=duration;
    clock_ticks=clock_hz; pets=programs=resets=fail_wdt=0; stop_ticks=0;
}
int main(void) {
    assert(zorn26_platform_trial_admit());
    seconds=-1; assert(!zorn26_platform_trial_admit());
    seconds=29; assert(!zorn26_platform_trial_admit());
    seconds=1201; assert(!zorn26_platform_trial_admit());
    seconds=300; assert(zorn26_platform_trial_admit());
    seconds=0; disk=0; enabled=1; assert(!zorn26_platform_trial_admit());
    disk=1; enabled=0; watchdog=0; assert(!zorn26_platform_trial_admit());
    watchdog=1; prearmed=0; assert(!zorn26_platform_trial_admit());
    prearmed=1; signed_root=0; assert(!zorn26_platform_trial_admit());
    signed_root=1; ramdisk=1; assert(!zorn26_platform_trial_admit()); ramdisk=0;

    fresh(300); assert(zorn26_platform_trial_start()); assert(programs==1);
    assert(terminal_deadline==clock_ticks+300*clock_hz);
    assert(setjmp(escape)==0 ? (worker(0,0),false) : true);
    assert(resets==1 && clock_ticks>=terminal_deadline && !zorn26_platform_recovery_ready());

    fresh(0); assert(zorn26_platform_trial_start()); assert(programs==1);
    assert(!zorn26_platform_trial_start()); assert(terminal_deadline==0);
    stop_ticks=clock_ticks+600*clock_hz;
    int outcome=setjmp(escape);
    if (!outcome) worker(0,0);
    assert(outcome==2 && resets==0 && pets>=60);
    assert(zorn26_platform_recovery_ready());
    assert(zorn26_platform_trial_remaining_us()==1200000000ull);
    clock_ticks+=3600*clock_hz; assert(zorn26_platform_recovery_ready());
    stop_ticks=0; fail_wdt=1;
    outcome=setjmp(escape);
    if (!outcome) worker(0,0);
    assert(outcome==1 && resets==1);
    return 0;
}
'''
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        path = tmp / "test.c"
        path.write_text(preamble + text + tests)
        subprocess.run(["xcrun", "clang", "-O2", "-Wall", "-Wextra", "-Werror",
                        "-fsanitize=address,undefined", str(path), "-o", str(tmp / "test")], check=True)
        subprocess.run([str(tmp / "test")], check=True)
    print("PASS 300s bounded baseline; 600s unlimited run; WDT every 10s and WDT-error reset; admission gates")


if __name__ == "__main__":
    test(Path(sys.argv[1]))
