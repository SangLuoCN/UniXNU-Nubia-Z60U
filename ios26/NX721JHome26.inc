// SPDX-License-Identifier: BSD-2-Clause-Patent
// Consumer Menu (Home), as in NX769J SweetHIDButtons. This object is linked
// only by the explicit NX721J Home/touch candidate builder.
#include "hid/IOHIDEventService.h"
#include "hid/IOHIDEvent.h"
#include <IOKit/hid/IOHIDUsageTables.h>
#include <IOKit/IOPlatformExpert.h>
#include <kern/clock.h>
#include <kern/sched_prim.h>
#include <pexpert/pexpert.h>
#include "NX721JHomePolicy26.h"

class NX721JHome26 : public IOHIDEventService {
    OSDeclareDefaultStructors(NX721JHome26);
    IOWorkLoop *loop_ = nullptr;
    static IOReturn send(OSObject *owner, void *value, void *, void *, void *) {
        auto *self = OSDynamicCast(NX721JHome26, owner);
        if (!self) return kIOReturnBadArgument;
        IOHIDEvent *event = IOHIDEvent::keyboardEvent(mach_absolute_time(),
            kHIDPage_Consumer, kHIDUsage_Csmr_Menu, value != nullptr);
        if (!event) return kIOReturnNoMemory;
        self->dispatchEvent(event);
        event->release();
        return kIOReturnSuccess;
    }
public:
    IOWorkLoop *getWorkLoop() const override { return loop_; }
    bool start(IOService *provider) override {
        loop_ = IOWorkLoop::workLoop();
        return loop_ && IOHIDEventService::start(provider) &&
            setProperty("HIDDefaultBehavior", kOSBooleanTrue) &&
            setProperty("Built-In", kOSBooleanTrue);
    }
    void free() override { OSSafeReleaseNULL(loop_); IOHIDEventService::free(); }
    IOReturn key(bool down) {
        return _hidGate ? _hidGate->runAction(send, down ? this : nullptr) : kIOReturnNotReady;
    }
protected:
    UInt32 getPrimaryUsagePage() override { return kHIDPage_Consumer; }
    UInt32 getPrimaryUsage() override { return kHIDUsage_Csmr_ConsumerControl; }
    OSString *getProduct() override { return OSString::withCString("NX721J Home Input"); }
};
OSDefineMetaClassAndStructors(NX721JHome26, IOHIDEventService);

namespace nx721j_home_detail {
uint32_t started;
IOService *platform;
NXHome::Policy policy;
void worker(void *, wait_result_t) {
    thread_set_thread_name(current_thread(), "nx721j-home26");
    auto *hid = new NX721JHome26;
    bool initialized = hid && hid->init();
    bool attached = initialized && hid->attach(platform);
    if (!attached || !hid->start(platform)) {
        if (attached) hid->detach(platform);
        if (hid) hid->release();
        platform->release();
        printf("NX721J HOME start failed\n"); return;
    }
    hid->registerService();
    printf("NX721J HOME registered delay=%u count=%u interval=%u\n",
        policy.delay, policy.count, policy.interval);
    IOSleep(policy.delay * 1000);
    for (unsigned i=0; i<policy.count; ++i) {
        // Always release, including after an ambiguous/error press result.
        auto result=NXHome::pulse([&](bool down) { return int(hid->key(down)); },
                                  [](unsigned ms) { IOSleep(ms); });
        int down=result.down, up=result.up;
        printf("NX721J HOME pulse=%u down=%x up=%x (dispatch only)\n",i+1,down,up);
        if (up != kIOReturnSuccess || down != kIOReturnSuccess) break;
        if (i+1<policy.count) IOSleep(policy.interval * 1000);
    }
    // Keep the registered service alive for BackBoard; never repeat on a timer.
    platform->release();
}
}
extern "C" void nx721j_home_start26(IOService *provider) {
    using namespace nx721j_home_detail;
    NXHome::Policy selected{120,3,30};
    PE_parse_boot_argn("nx721j-home-delay", &selected.delay, sizeof(selected.delay));
    PE_parse_boot_argn("nx721j-home-count", &selected.count, sizeof(selected.count));
    PE_parse_boot_argn("nx721j-home-interval", &selected.interval, sizeof(selected.interval));
    if (!NXHome::valid(selected) || !selected.count || !provider || provider!=IOService::getPlatform()) return;
    uint32_t expected=0;
    if (!__atomic_compare_exchange_n(&started,&expected,1u,false,__ATOMIC_ACQ_REL,__ATOMIC_ACQUIRE)) return;
    policy=selected; platform=provider; platform->retain();
    thread_t thread=THREAD_NULL;
    if (kernel_thread_start(worker,nullptr,&thread)!=KERN_SUCCESS) {
        platform->release(); printf("NX721J HOME worker failed\n"); return;
    }
    thread_deallocate(thread);
}
