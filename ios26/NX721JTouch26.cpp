// SPDX-License-Identifier: BSD-2-Clause-Patent
// Berlin-D input adapter for the serialized, exclusively owned SE1 bus.
// The board owner must keep the GENI engine and provider live until detach.
// All calls arrive on the same sleepable workloop, never in the IRQ handler.
#include <IOKit/IOService.h>
#include <IOKit/IOPlatformExpert.h>
#include <pexpert/pexpert.h>
#include <kern/clock.h>
#include <kern/sched_prim.h>
#include <machine/machine_routines.h>
#include <libkern/libkern.h>
#include "ZornTouchEventService26.h"
#include "ZornTouchPlatformStart26.h"
#include "ZornTouchTrialSnapshot26.h"
#include "NX721JGoodix26.h"
#include "ZornFt3683Trace313.h"
// The original counter layout is consumed by the CPU and GPU frequency
// governors. It observes normalized contacts, not the FT3683 wire format.
static ZornFt3683Trace313::Trace contactTrace;
extern "C" bool zorn26_ft3683_trace313(uint32_t (&out)[ZornFt3683Trace313::Count]) {
    return contactTrace.snapshot(out);
}
extern "C" {
#include "GeniSpi.h"
volatile uint32_t zorn_touch_perf[8]{};
volatile uint32_t zorn_touch_spi_diag[6] = {UINT32_MAX};
volatile uint32_t zorn_touch_active_contacts = 0;
uint32_t zorn_touch_epoch = 0;
uint32_t zorn_touch_motion[4]{};
}

namespace {
enum class State : uint32_t { Disabled, AwaitSE1, Probing, Running, InFlight, Stopping };
uint32_t state = 0;
uint32_t remaining = 0;
bool continuous = false;
bool normal() {
    return preemption_enabled() && ml_get_interrupts_enabled() && !ml_at_interrupt_context();
}
bool change(State from, State to) {
    uint32_t prior = uint32_t(from);
    return __atomic_compare_exchange_n(&state, &prior, uint32_t(to), false, __ATOMIC_ACQ_REL,
                                       __ATOMIC_ACQUIRE);
}
void store(State s) { __atomic_store_n(&state, uint32_t(s), __ATOMIC_RELEASE); }
struct Transport {
    geni_spi *se;
    bool transfer(const uint8_t *tx, uint8_t *rx, size_t n) {
        int rc = geni_spi_transfer(se, tx, rx, n, 0);
        if (rc == GENI_ERR_TIMEOUT) __atomic_fetch_add(zorn_touch_spi_diag + 1, 1u, __ATOMIC_RELAXED);
        if (rc) __atomic_fetch_add(zorn_touch_perf + 2, 1u, __ATOMIC_RELAXED);
        return rc == 0;
    }
};
NXGoodix::Reader reader{};
NXGoodix::Panel panel{};
Transport bus{};
ZornContacts::Frame previous{};
IOService *provider;
ZornTouchEventService26 *hid;
unsigned delta(unsigned a, unsigned b) { return a > b ? a - b : b - a; }
void commit(const ZornContacts::Frame &frame) {
    if (frame.count > 1) __atomic_fetch_add(zorn_touch_motion + 3, 1u, __ATOMIC_RELAXED);
    if (frame.count == 1 && previous.count == 1 && frame.points[0].id == previous.points[0].id) {
        __atomic_fetch_add(zorn_touch_motion, delta(frame.points[0].x, previous.points[0].x),
                           __ATOMIC_RELAXED);
        __atomic_fetch_add(zorn_touch_motion + 1, delta(frame.points[0].y, previous.points[0].y),
                           __ATOMIC_RELAXED);
        __atomic_fetch_add(zorn_touch_motion + 2, 1u, __ATOMIC_RELAXED);
    }
    previous = frame;
    __atomic_store_n(&zorn_touch_active_contacts, frame.count, __ATOMIC_RELEASE);
    uint32_t epoch = __atomic_load_n(&zorn_touch_epoch, __ATOMIC_RELAXED);
    if ((epoch & 1u) != (frame.count != 0))
        __atomic_store_n(&zorn_touch_epoch, epoch + 1, __ATOMIC_RELEASE);
}
} // namespace

extern "C" void zorn26_touch_platform_start(IOService *platform) {
    unsigned selected = 0, record = 0, mode = 0, limit = 0;
    if (!normal() || !platform || platform != IOService::getPlatform() ||
        !PE_parse_boot_argn("zorn26_touch", &selected, sizeof(selected)) || selected != 1 ||
        (PE_parse_boot_argn("zorn26_platform_record", &record, sizeof(record)) && record))
        return;
    PE_parse_boot_argn("zorn26_touch_continuous", &mode, sizeof(mode));
    PE_parse_boot_argn("zorn26_touch_limit", &limit, sizeof(limit));
    if (mode > 1 || (mode && limit) || (!mode && !limit) || !change(State::Disabled, State::Probing))
        return;
    continuous = mode == 1;
    remaining = limit;
    store(State::AwaitSE1);
}

// Called by the board SPI owner after power, clock, pinmux and exclusivity are established.
// Coordinates come from the touch controller configuration, not the display dimensions.
extern "C" IOReturn nx721jGoodixAttach26(IOService *owner, geni_spi *se,
                                         const NXGoodix::Panel *limits) {
    if (!normal() || !owner || !se || !limits || !limits->maxX || !limits->maxY ||
        se->info.protocol != GENI_PROTO_SPI || se->last_mode || se->last_cs || !se->poll_limit ||
        !se->se.rd || !se->se.wr || !se->se.delay_us || !se->cur_speed_hz ||
        se->cur_speed_hz > 20000000 || se->use_dma || se->info.fifo_disabled)
        return kIOReturnBadArgument;
    if (!change(State::AwaitSE1, State::Probing)) return kIOReturnNotReady;
    auto reject = [](IOReturn rc) {
        bus.se = nullptr;
        __atomic_store_n(zorn_touch_spi_diag, uint32_t(rc), __ATOMIC_RELEASE);
        store(State::AwaitSE1);
        return rc;
    };
    bus.se = se;
    if (!reader.probe(bus)) return reject(kIOReturnNoDevice);
    auto *service = new ZornTouchEventService26;
    if (!service) return reject(kIOReturnNoMemory);
    if (!service->init() || !service->attach(owner)) {
        service->release();
        return reject(kIOReturnNotAttached);
    }
    if (!service->start(owner)) {
        service->detach(owner);
        service->release();
        return reject(kIOReturnError);
    }
    owner->retain();
    provider = owner;
    hid = service;
    panel = *limits;
    service->registerService();
    __atomic_store_n(zorn_touch_perf + 3, 1u, __ATOMIC_RELAXED);
    __atomic_store_n(zorn_touch_perf + 4, se->cur_speed_hz / 1000000, __ATOMIC_RELAXED);
    __atomic_store_n(zorn_touch_spi_diag, 0u, __ATOMIC_RELEASE);
    store(State::Running);
    return kIOReturnSuccess;
}

extern "C" IOReturn nx721jGoodixPoll26(IOService *owner) {
    if (!normal() || !change(State::Running, State::InFlight)) return kIOReturnNotReady;
    if (owner != provider || (!continuous && !remaining)) {
        store(State::Running);
        return kIOReturnNotPermitted;
    }
    if (!continuous) --remaining;
    uint64_t begin = mach_absolute_time(), ns = 0;
    ZornContacts::Frame frame{};
    NXGoodix::Result r = reader.poll(bus, panel, frame);
    IOReturn status = kIOReturnIOError;
    if (r == NXGoodix::Result::Frame) {
        status = hid->submitFrame(frame);
        if (status == kIOReturnSuccess) {
            commit(frame);
            __atomic_fetch_add(zorn_touch_perf, 1u, __ATOMIC_RELAXED);
        }
    } else if (r == NXGoodix::Result::Idle)
        status = kIOReturnNotReady;
    else if (r == NXGoodix::Result::Unsupported)
        status = kIOReturnUnsupported;
    contactTrace.poll(r != NXGoodix::Result::Transport,
                      r == NXGoodix::Result::Frame ? &frame : nullptr, status == kIOReturnSuccess);
    absolutetime_to_nanoseconds(mach_absolute_time() - begin, &ns);
    __atomic_fetch_add(zorn_touch_perf + 1, uint32_t(ns / 1000), __ATOMIC_RELAXED);
    store(State::Running);
    return status;
}

extern "C" IOReturn nx721jGoodixDetach26(IOService *owner) {
    if (!normal() || !change(State::Running, State::Stopping)) return kIOReturnBusy;
    if (provider != owner) {
        store(State::Running);
        return kIOReturnNotPermitted;
    }
    if (previous.count && hid->submitFrame({}) == kIOReturnSuccess) contactTrace.forceRelease();
    hid->stop(provider);
    hid->detach(provider);
    hid->release();
    hid = nullptr;
    provider->release();
    provider = nullptr;
    bus.se = nullptr;
    reader = {};
    commit({});
    store(State::Disabled);
    return kIOReturnSuccess;
}
int ZornTouchFormatTrialSnapshot26(char *out, size_t size) {
    if (!out || !size) return -1;
    return snprintf(out, size, "NX721J Berlin-D state=%u frames=%u timeouts=%u",
                    __atomic_load_n(&state, __ATOMIC_ACQUIRE),
                    __atomic_load_n(zorn_touch_perf, __ATOMIC_RELAXED),
                    __atomic_load_n(zorn_touch_spi_diag + 1, __ATOMIC_RELAXED));
}
