"""Inject source milestones in a disposable, pinned 23G90 build tree."""
from pathlib import Path
import re
def require(ok,msg):
    if not ok:
        raise ValueError(msg)
source=Path(globals()['prepared_xnu']).resolve(strict=True)
init='osfmk/arm/arm_init.c'
pe='pexpert/arm/pe_init.c'
start='osfmk/kern/startup.c'
bsd='bsd/kern/bsd_init.c'
video='osfmk/console/video_console.c'
paths=(init,pe,start,bsd,video)
if globals().get('nx_diagnostic'):
    require((source/'pexpert/pexpert/arm64/NX721J.h').is_file(), 'missing NX721J header')
    require('osfmk/arm64/houji_pac_config.c standard' in (source/'osfmk/conf/files.arm64').read_text(),
            'missing loader metadata source')
else:
    require('zorn26_boot_stage328(0xa7)' in (source/pe).read_text(), 'missing iOS 26 reference layer')
before={n:(source/n).read_text(encoding='utf-8') for n in paths}
src=dict(before)
# No early C calls between the idle thread and scheduler. These two stages are RAM stores only.
decl="""#if defined(NX721J_BOOT_TRACE) && NX721J_BOOT_TRACE
#if !defined(ARM64_BOARD_CONFIG_NX721J) || !ARM64_BOARD_CONFIG_NX721J || !defined(__arm64e__) || !DEVELOPMENT
#error NX721J_BOOT_TRACE requires the NX721J arm64e development configuration
#endif
extern volatile unsigned int nx721j_boot_seen[40];
extern void nx721j_boot_mark(unsigned int stage);
#define NX721J_MARK(n) nx721j_boot_mark(n)
#define NX721J_RECORD(n) do { nx721j_boot_seen[(n)-1] = 1U; } while (0)
#else
#define NX721J_MARK(n) do { } while (0)
#define NX721J_RECORD(n) do { } while (0)
#endif
"""
for name in paths:
    at=src[name].index('#include')
    require(at==0 or src[name][at-1]=='\n','include indentation')
    src[name]=src[name][:at]+decl+'\n'+src[name][at:]
# With this switch, no platform physical address or unqualified DT region is used.
# Stock XNU still owns the header initialization, length and CRC code.
ram="""#if defined(NX721J_BOOT_TRACE) && NX721J_BOOT_TRACE
	static unsigned char nx721j_ram_log[262144 + sizeof(struct embedded_panic_header)]
	    __attribute__((aligned(16384)));
	DTEntry nx721j_pram;
	if (gPanicBase || gPanicSize || panic_info || panic_text_len ||
	    SecureDTLookupEntry(0, "pram", &nx721j_pram) == kSuccess) {
		return;
	}
	gPanicBase = (vm_offset_t)nx721j_ram_log;
	panic_text_len = 262144;
	gPanicSize = sizeof(nx721j_ram_log);
#elif defined(PLATFORM_PANIC_LOG_PADDR)"""
require(src[pe].count('#ifdef PLATFORM_PANIC_LOG_PADDR')==1,'panic switch')
src[pe]=src[pe].replace('#ifdef PLATFORM_PANIC_LOG_PADDR',ram)
# Every mark refreshes prior cells so reacquiring the screen need not destroy the last milestones.
# Strictly require the XNU-owned kernel mapping of the known NX721J boot framebuffer.
draw="""#if defined(NX721J_BOOT_TRACE) && NX721J_BOOT_TRACE
volatile unsigned int nx721j_boot_seen[40];

void
nx721j_boot_mark(unsigned int stage)
{
	static const unsigned int colors[5] = {
		0xff42dbff, 0xff83f767, 0xffffcb46, 0xffff87df, 0xffffffff
	};
	static const unsigned short digits[10] = {
		0x7b6f, 0x2492, 0x73e7, 0x73cf, 0x5bc9,
		0x79cf, 0x79ef, 0x7249, 0x7bef, 0x7bcf
	};
	if (stage < 1 || stage > 40) {
		return;
	}
	NX721J_RECORD(stage);
	/* Until PE_create_console returns we have only RAM diagnostics. */
	if (stage < 5 || !lastVideoMapKmap || !lastVideoVirt ||
	    vinfo.v_baseaddr != lastVideoVirt || (lastVideoVirt & 0x3fffUL) ||
	    (lastVideoVirt >> 48) != 0xffffUL ||
	    lastVideoVirt > ~0UL - lastVideoMapSize ||
	    vinfo.v_physaddr != 0xe3940000ULL || vinfo.v_width != 1116 ||
	    vinfo.v_height != 2480 || vinfo.v_depth != 32 || vinfo.v_rowbytes != 4464 ||
	    lastVideoMapSize < 2480UL * 4464) {
		return;
	}
	volatile unsigned int *fb = (volatile unsigned int *)lastVideoVirt;
	for (unsigned int n = 0; n < 40; ++n) {
		if (!nx721j_boot_seen[n]) {
			continue;
		}
		unsigned int row = n / 8, col = n % 8;
		for (unsigned int d = 0; d < 2; ++d) {
			unsigned int bits = digits[d ? (n + 1) % 10 : (n + 1) / 10];
			for (unsigned int y = 0; y < 5; ++y) {
				for (unsigned int x = 0; x < 3; ++x) {
					unsigned int c = (bits & (1U << (14 - y * 3 - x))) ? colors[row] : 0xff000000;
					unsigned int left = 68 + col * 130 + d * 36 + x * 9;
					unsigned int top = 1600 + row * 80 + y * 9;
					for (unsigned int j = 0; j < 9; ++j) {
						for (unsigned int i = 0; i < 9; ++i) {
							fb[(top + j) * 1116 + left + i] = c;
						}
					}
				}
			}
		}
	}
	__asm__ volatile ("dsb ishst" ::: "memory");
}
#endif
"""
key='static boolean_t    lastVideoMapKmap = FALSE;\n'
require(src[video].count(key)==1,'video anchor')
src[video]=src[video].replace(key,key+'\n'+draw)
points=[]
def mark(file,anchor,when='after',store=False):
    n=len(points)+1
    matches=list(re.finditer(r'^(\t+)'+re.escape(anchor)+r'(?:[ \t]+/\*.*\*/)?$',src[file],re.M))
    require(len(matches)==1,(file,anchor,len(matches)))
    m=matches[0]
    record=m[1]+('NX721J_RECORD' if store else 'NX721J_MARK')+f'({n});'
    if when=='inside': record='\t'+record
    value=(record+'\n'+m[0]) if when=='before' else (m[0]+'\n'+record)
    src[file]=src[file][:m.start()]+value+src[file][m.end():]
    points.append(dict(number=n,source=file,position=when,anchor=anchor,ram_only=store or n<5))
mark(init,'arm_vm_init(xmaxmem, args);',store=True)
mark(init,'PE_create_console();','before',True)
mark(pe,'check_for_panic_log();','before',True)
mark(pe,'check_for_panic_log();',store=True)
mark(init,'PE_create_console();')
mark(init,'PE_init_printf(FALSE);')
mark(init,'PE_init_platform(TRUE, &BootCpuData);')
mark(init,'machine_startup(args);','before')
mark(start,'console_init();')
mark(start,'kernel_startup_initialize_upto(STARTUP_SUB_MACH_IPC);')
mark(start,'machine_init();')
mark(start,'result = kernel_thread_create((thread_continue_t)kernel_bootstrap_thread, NULL, MAXPRI_KERNEL, &thread);','before')
mark(start,'idle_thread_create(processor, idle_thread);','before',True)
mark(start,'idle_thread_create(processor, idle_thread);',store=True)
mark(start,'sched_startup();')
mark(start,'thread_daemon_init();')
mark(start,'kernel_startup_initialize_upto(STARTUP_SUB_THREAD_CALL);')
mark(start,'mapping_adjust();')
mark(start,'phys_carveout_init();')
mark(start,'kernel_startup_initialize_upto(STARTUP_SUB_SYSCTL);')
mark(start,'PE_init_iokit();','before')
mark(pe,'InitIOKit(PE_state.deviceTreeHead);','before')
mark(pe,'InitIOKit(PE_state.deviceTreeHead);')
mark(pe,'ConfigureIOKit();')
mark(start,'PE_init_iokit();')
mark(start,'kernel_startup_initialize_upto(STARTUP_SUB_EARLY_BOOT);')
mark(start,'initialize_screen(NULL, kPEAcquireScreen);','before')
mark(start,'initialize_screen(NULL, kPEAcquireScreen);')
mark(start,'load_static_trust_cache();')
mark(start,'kernel_startup_initialize_upto(STARTUP_SUB_LOCKDOWN);')
mark(start,'machine_lockdown();','before')
mark(start,'machine_lockdown();')
mark(pe,'zalloc_iokit_lockdown();','before')
mark(pe,'zalloc_iokit_lockdown();')
mark(pe,'StartIOKitMatching();')
mark(start,'bsd_init();','before')
mark(bsd,'setconf();','before')
mark(bsd,'setconf();')
mark(bsd,'if (0 == (err = vfs_mountroot())) {','inside')
mark(bsd,'load_init_program(p);','before')
require(len(points)==40,'stage count')
import json, shutil
local=Path(__file__).resolve().parent
require(json.loads((local/'stages.json').read_text())==points,'unexpected checkpoint order')
anchor='#include <machine/machine_routines.h>'
require(src[pe].count(anchor)==1,'machine header')
src[pe]=src[pe].replace(anchor,anchor+"""
#if defined(NX721J_BOOT_TRACE) && NX721J_BOOT_TRACE
#include <arm/memory_types.h>
#include "nx721j_ufs.h"
#endif""")
anchor='\tNX721J_MARK(22);'
require(src[pe].count(anchor)==1,'IOKit anchor')
src[pe]=src[pe].replace(anchor,anchor+"""
#if defined(NX721J_BOOT_TRACE) && NX721J_BOOT_TRACE
	nx721j_ufs_handoff();
#endif""")
for name in ('survey.h','nx721j_ufs.h'):
    shutil.copyfile(local/name,(source/pe).parent/name)
for name in paths:
    (source/name).write_text(src[name])
print('Applied 40 NX721J source checkpoints to the build tree')
