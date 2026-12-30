// SPDX-License-Identifier: BSD-2-Clause-Patent
// NX769J Berlin-D GPIO-SPI bring-up, with NX721J power and iOS26 HID framing.
#include <IOKit/IOService.h>
#include <IOKit/IOPlatformExpert.h>
#include <pexpert/pexpert.h>
#include <kern/clock.h>
#include <kern/sched_prim.h>
#include <stdarg.h>
#include "ZornTouchEventService26.h"
#include "ZornTouchPlatformStart26.h"
#include "ZornTouchTrialSnapshot26.h"
#include "ZornFt3683Trace313.h"
#include "NX721JGoodix26.h"
#include "NX721JTouchLayout26.h"
#include "NX721JTouchBus26.inc"

#include "NX721JHome26.inc"

extern "C" {
volatile uint32_t zorn_touch_perf[8]{};
volatile uint32_t zorn_touch_spi_diag[6] = {UINT32_MAX};
volatile uint32_t zorn_touch_active_contacts = 0;
uint32_t zorn_touch_epoch = 0;
uint32_t zorn_touch_motion[4]{};
}
namespace nx721j_touch_bus {
void line(const char *fmt, ...) {
    char text[192]; va_list ap; va_start(ap,fmt);
    vsnprintf(text,sizeof(text),fmt,ap); va_end(ap);
    printf("NX721J TOUCH %s\n",text);
}
}
namespace {
volatile uint32_t state;
IOService *provider;
ZornTouchEventService26 *hid;
NXGoodix::Reader reader;
// Raw limits from the selected NX721J Recovery DT. The explicit height-fill
// profile applies its inverse transform before sending normalized HID frames.
constexpr NXGoodix::Panel panel{17856,39680,false,false,false};
ZornContacts::Frame previous;
ZornFt3683Trace313::Trace contactTrace;
struct Bus {
    bool transfer(const uint8_t *tx,uint8_t *rx,size_t n) {
        return nx721j_touch_bus::transfer(tx,rx,n);
    }
} bus;
void setState(uint32_t value) {
    __atomic_store_n(&state,value,__ATOMIC_RELEASE);
    nx721j_touch_bus::line("state=%u frames=%u errors=%u",value,
        __atomic_load_n(zorn_touch_perf,__ATOMIC_RELAXED),
        __atomic_load_n(zorn_touch_perf+2,__ATOMIC_RELAXED));
}
void commit(const ZornContacts::Frame &f) {
    __atomic_store_n(&zorn_touch_active_contacts,f.count,__ATOMIC_RELEASE);
    uint32_t epoch=__atomic_load_n(&zorn_touch_epoch,__ATOMIC_RELAXED);
    if ((epoch&1u)!=(f.count!=0)) __atomic_store_n(&zorn_touch_epoch,epoch+1,__ATOMIC_RELEASE);
    if (f.count>1) __atomic_fetch_add(zorn_touch_motion+3,1u,__ATOMIC_RELAXED);
    if (f.count==1 && previous.count==1 && f.points[0].id==previous.points[0].id) {
        auto delta=[](unsigned a,unsigned b){return a>b?a-b:b-a;};
        __atomic_fetch_add(zorn_touch_motion,delta(f.points[0].x,previous.points[0].x),__ATOMIC_RELAXED);
        __atomic_fetch_add(zorn_touch_motion+1,delta(f.points[0].y,previous.points[0].y),__ATOMIC_RELAXED);
        __atomic_fetch_add(zorn_touch_motion+2,1u,__ATOMIC_RELAXED);
    }
    previous=f;
}
bool handshake() {
    uint8_t confirm[8], back[8]{}; memset(confirm,0xaa,sizeof(confirm));
    for (unsigned i=0;i<5;++i) {
        nx721j_touch_bus::spi_write(0x10000,confirm,sizeof(confirm));
        nx721j_touch_bus::spi_read(0x10000,back,sizeof(back));
        if (!memcmp(confirm,back,sizeof(back))) {
            IOSleep(100);
            return reader.probe(bus);
        }
        IOSleep(5);
    }
    return false;
}
void worker(void *,wait_result_t) {
    thread_set_thread_name(current_thread(),"nx721j-goodix26");
    if (!nx721j_touch_bus::bus_init()) { setState(101); return; }
    setState(2);
    if (!nx721j_touch_bus::iovdd_on()) { setState(102); return; }
    nx721j_touch_bus::chip_power(true);
    if (!handshake()) {
        setState(103); nx721j_touch_bus::chip_power(false); return;
    }
    setState(3);
    auto *service=new ZornTouchEventService26;
    if (!service || !service->init()) {
        if (service) service->release(); setState(104); return;
    }
    if (!service->attach(provider)) { service->release(); setState(105); return; }
    if (!service->start(provider)) {
        service->detach(provider); service->release(); setState(106); return;
    }
    hid=service; hid->registerService();
    __atomic_store_n(zorn_touch_perf+3,1u,__ATOMIC_RELAXED);
    __atomic_store_n(zorn_touch_spi_diag,0u,__ATOMIC_RELEASE);
    nx721j_touch_bus::line("9916R running event=0x%x irq=%d normalized 17856x39680",
                          reader.address,nx721j_touch_bus::irq_level());
    setState(4);
    uint32_t polls=0,bad=0,diagnostics=0,downDiagnostics=0;
    uint16_t announcedTypes=0;
#if defined(NX721J_TOUCH_HEIGHT_FILL26)
    constexpr NXTouchLayout26::Geometry geometry{NX721J_TOUCH_WIDTH26,NX721J_TOUCH_HEIGHT26,1116,2480};
    static_assert(geometry.width==1206 && geometry.height==2622,"Unexpected phone canvas");
    nx721j_touch_bus::line("mapping=height-fill-centred-crop logical=%ux%u panel=1116x2480",
                          geometry.width,geometry.height);
#endif
    for (;;) {
        ++polls;
        if (nx721j_touch_bus::irq_pending()) {
            ZornContacts::Frame frame{};
            auto result=reader.poll(bus,panel,frame);
#if defined(NX721J_TOUCH_HEIGHT_FILL26)
            if (result==NXGoodix::Result::Frame && !NXTouchLayout26::heightFill(frame,geometry))
                result=NXGoodix::Result::Invalid;
#endif
            bool delivered=false;
            if (result==NXGoodix::Result::Frame) {
                if (reader.lastInfo.types & ~announcedTypes) {
                    announcedTypes |= reader.lastInfo.types;
                    nx721j_touch_bus::line("types=%x reported=%u accepted=%u stylus-skipped=%u",
                        reader.lastInfo.types,reader.lastInfo.reported,frame.count,reader.lastInfo.skippedStylus);
                }
                delivered=hid->submitFrame(frame)==kIOReturnSuccess;
                if (delivered && frame.count && !previous.count && downDiagnostics++<8)
                    nx721j_touch_bus::line("down id=%u normalized=%u,%u contacts=%u",
                        frame.points[0].id,frame.points[0].x,frame.points[0].y,frame.count);
                if (delivered) { commit(frame); __atomic_fetch_add(zorn_touch_perf,1u,__ATOMIC_RELAXED); }
                bad=0;
            } else if (result!=NXGoodix::Result::Idle) {
                __atomic_fetch_add(zorn_touch_perf+2,1u,__ATOMIC_RELAXED);
                ++bad;
                // NX769J acknowledges discarded reports too. Without this,
                // a corrupt/stylus report holds IRQ low and is read repeatedly
                // until our eight-error reset, losing subsequent contacts.
                // Do not ACK a transfer failure: the current header is unknown.
                if (result!=NXGoodix::Result::Transport) {
                    const uint8_t zero=0;
                    nx721j_touch_bus::spi_write(reader.address,&zero,1);
                }
                if (bad==1 && diagnostics++<8)
                    nx721j_touch_bus::line("discard result=%u status=%x count=%u contact-tag=%x",
                        unsigned(result),reader.event[0],reader.event[2]&15,reader.event[8]);
            }
            contactTrace.poll(result!=NXGoodix::Result::Transport,
                result==NXGoodix::Result::Frame?&frame:nullptr,delivered);
            // A reset request or corrupt stuck report must not leave a finger
            // held forever. Reinitialize protocol only; never upload firmware.
            if (bad>=8) {
                if (hid->submitFrame({})==kIOReturnSuccess) commit({});
                reader={}; nx721j_touch_bus::chip_reset_pulse();
                if (!handshake()) { setState(107); return; }
                bad=0;
            }
        }
        if (!(polls%2500)) nx721j_touch_bus::line("polls=%u frames=%u errors=%u active=%u irq=%d",
            polls,__atomic_load_n(zorn_touch_perf,__ATOMIC_RELAXED),
            __atomic_load_n(zorn_touch_perf+2,__ATOMIC_RELAXED),
            __atomic_load_n(&zorn_touch_active_contacts,__ATOMIC_RELAXED),nx721j_touch_bus::irq_level());
        IOSleep(previous.count?1:4);
    }
}
}
extern "C" bool zorn26_ft3683_trace313(uint32_t (&out)[ZornFt3683Trace313::Count]) {
    return contactTrace.snapshot(out);
}
extern "C" void zorn26_touch_platform_start(IOService *platform) {
    nx721j_home_start26(platform);
    unsigned enabled=1,record=0; uint32_t expected=0;
    PE_parse_boot_argn("zorn26_touch",&enabled,sizeof(enabled));
    PE_parse_boot_argn("zorn26_platform_record",&record,sizeof(record));
    if (!enabled || record || !platform || platform!=IOService::getPlatform() ||
        !__atomic_compare_exchange_n(&state,&expected,1u,false,__ATOMIC_ACQ_REL,__ATOMIC_ACQUIRE)) return;
    platform->retain(); provider=platform;
    thread_t thread=THREAD_NULL;
    if (kernel_thread_start(worker,nullptr,&thread)!=KERN_SUCCESS) {
        provider->release(); provider=nullptr; setState(108); return;
    }
    thread_deallocate(thread);
}
int ZornTouchFormatTrialSnapshot26(char *out,size_t size) {
    if (!out || !size) return -1;
    return snprintf(out,size,"NX721J GPIO Berlin-D state=%u frames=%u errors=%u",
        __atomic_load_n(&state,__ATOMIC_ACQUIRE),__atomic_load_n(zorn_touch_perf,__ATOMIC_RELAXED),
        __atomic_load_n(zorn_touch_perf+2,__ATOMIC_RELAXED));
}
