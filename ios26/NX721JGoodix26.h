// SPDX-License-Identifier: BSD-2-Clause-Patent
// Berlin-D protocol, based on the GT9916 wire layout documented in Linux
// drivers/input/touchscreen/goodix_berlin_{core,spi}.c at 458c6079fc1d.
// No board addresses, GPIO, firmware updates or power sequencing here.
#pragma once
#include <stddef.h>
#include <stdint.h>
#include "ZornTouchTypes.h"

namespace NXGoodix {
enum class Result { Frame, Idle, Transport, Invalid, Unsupported };
struct Panel {
    uint16_t maxX, maxY;
    bool swapXY, invertX, invertY;
};
struct FrameInfo {
    uint16_t types = 0;
    uint8_t reported = 0, skippedStylus = 0;
};
inline uint16_t le16(const uint8_t *p) { return uint16_t(p[0]) | (uint16_t(p[1]) << 8); }
inline bool checksum(const uint8_t *p, size_t n) {
    if (!p || n < 3) return false;
    uint32_t sum = 0;
    for (size_t i = 0; i < n - 2; i++)
        sum += p[i];
    return uint16_t(sum) == le16(p + n - 2);
}
inline bool eventAddress(const uint8_t *p, size_t n, uint32_t &address) {
    // IC info starts with length, version (16), feature (10), four counts,
    // and five variable-size lists of 16-bit frequencies.
    if (!p || n < 32 + 5 + 52 + 2 || n >= 1024 || le16(p) != n || !checksum(p, n)) return false;
    size_t at = 32;
    for (unsigned i = 0; i < 5; i++) {
        if (at >= n - 2) return false;
        const size_t count = p[at++];
        if (count > (n - 2 - at) / 2) return false;
        at += 2 * count;
    }
    if (n - 2 - at < 52) return false;
    const uint8_t *data = p + at + 44;
    uint32_t a = le16(data) | (uint32_t(le16(data + 2)) << 16);
    if (!a || a > UINT32_MAX - 89 || le16(data + 4) != 8 || le16(data + 6) != 8) return false;
    address = a;
    return true;
}
inline uint16_t scale(uint16_t v, uint16_t limit, bool flip) {
    uint32_t sample = flip ? limit - v : v;
    return uint16_t((sample * 32767u + limit / 2) / limit);
}
inline Result decode(const uint8_t *p, size_t n, const Panel &panel, ZornContacts::Frame &frame,
                     FrameInfo *info = nullptr) {
    if (!p || n < 8 || !panel.maxX || !panel.maxY) return Result::Invalid;
    if (p[0] == 0) return Result::Idle;
    if (!checksum(p, 8)) return Result::Invalid;
    if ((p[0] & 0xc0) != 0x80) return Result::Unsupported;
    unsigned count = p[2] & 15;
    if (count > 10 || (count && (n < 10 + count * 8 || !checksum(p + 8, 2 + count * 8))))
        return Result::Invalid;
    ZornContacts::Frame next{};
    FrameInfo observation{};
    observation.reported = uint8_t(count);
    unsigned seen = 0;
    for (unsigned i = 0; i < count; i++) {
        const uint8_t *q = p + 8 + i * 8;
        unsigned id = q[0] >> 4;
        const unsigned type = q[0] & 15;
        if (id >= 10 || seen & (1u << id)) return Result::Invalid;
        seen |= 1u << id;
        observation.types |= uint16_t(1u << type);
        // NX769J GoodixTouch and Linux Berlin process the same wire format:
        // 1/3 are stylus reports, not a reason to discard other fingers or
        // leave a previously pressed finger held. Preserve an empty up frame.
        if (type == 1 || type == 3) { ++observation.skippedStylus; continue; }
        uint16_t x = le16(q + 2), y = le16(q + 4);
        if (x > panel.maxX || y > panel.maxY) return Result::Invalid;
        x = scale(x, panel.maxX, panel.invertX);
        y = scale(y, panel.maxY, panel.invertY);
        next.points[next.count++] = {panel.swapXY ? y : x, panel.swapXY ? x : y,
                                     le16(q + 6), uint8_t(id)};
    }
    frame = next;
    if (info) *info = observation;
    return Result::Frame;
}

// The caller must hold the bus, supply its own persistent buffers and feed
// only the board owner's configured SPI mode 0 / CS0 controller.
struct Reader {
    uint8_t tx[1032], rx[1032], event[90];
    uint32_t address = 0;
    FrameInfo lastInfo{};
    void prefix(uint8_t opcode, uint32_t reg) {
        tx[0] = opcode;
        for (unsigned i = 0; i < 4; i++)
            tx[1 + i] = uint8_t(reg >> (24 - i * 8));
    }
    template <class Bus> bool read(Bus &bus, uint32_t reg, size_t n) {
        if (!n || n > 1024 || reg > UINT32_MAX - (n - 1)) return false;
        prefix(0xf1, reg);
        for (size_t i = 5; i < 8 + n; i++)
            tx[i] = i < 8 ? 0xff : 0;
        return bus.transfer(tx, rx, n + 8);
    }
    template <class Bus> bool probe(Bus &bus) {
        address = 0;
        if (!read(bus, 0x10014, 28) || !checksum(rx + 8, 28)) return false;
        const uint8_t *pid = rx + 8 + 10;
        if (pid[0] != '9' || pid[1] != '9' || pid[2] != '1' || pid[3] != '6') return false;
        if (!read(bus, 0x10070, 2)) return false;
        const unsigned n = le16(rx + 8);
        return n < 1024 && read(bus, 0x10070, n) && eventAddress(rx + 8, n, address);
    }
    template <class Bus> Result poll(Bus &bus, const Panel &panel, ZornContacts::Frame &frame) {
        lastInfo = {};
        if (!address || !read(bus, address, 26)) return Result::Transport;
        if (!rx[8]) return Result::Idle;
        if (!checksum(rx + 8, 8)) return Result::Invalid;
        for (unsigned i = 0; i < 26; i++)
            event[i] = rx[8 + i];
        unsigned count = event[2] & 15;
        if ((event[0] & 0xc0) != 0x80) return Result::Unsupported;
        if (count > 10) return Result::Invalid;
        size_t n = 26;
        if (count > 2) {
            const size_t extra = (count - 2) * 8;
            if (!read(bus, address + 26, extra)) return Result::Transport;
            for (size_t i = 0; i < extra; i++)
                event[n++] = rx[8 + i];
        }
        ZornContacts::Frame pending{};
        FrameInfo observation{};
        Result result = decode(event, n, panel, pending, &observation);
        if (result != Result::Frame) return result;
        // Only acknowledge a validated touch notification, never a reset request.
        prefix(0xf0, address);
        tx[5] = 0;
        if (!bus.transfer(tx, nullptr, 6)) return Result::Transport;
        frame = pending;
        lastInfo = observation;
        return result;
    }
};
} // namespace NXGoodix
