// R10: only the existing UFS worker may flush a frame. Never perform I/O
// from the loader, the service matching path or the panic handler.
#pragma once
namespace NxMilestones {
constexpr unsigned ExtraLimit = 24;
constexpr uint64_t FastUs = 15000000;
static_assert(2 + (295000000 + 749999) / 750000 +
              NxTrace::MaxEvents / NxTrace::Capacity + ExtraLimit < NxTrace::Count,
              "The 300 s trial must fit one 512-page log");

static inline bool prompt(uint32_t code) {
    return code == 0x118 || code == 0x119 || code == 0x120 || code == 0x121 ||
           code == 0x150 || code == 0x151 || code == 0x160 || code == 0x161 ||
           code == 0xdc || code == 0xdd || (code >= 0xe1 && code <= 0xe3);
}

struct Schedule {
    uint64_t deadline;
    unsigned expedited;
    unsigned pollMs(uint64_t now) const { return now < deadline ? 5u : 150u; }
    bool flush(bool regular, bool priority) {
        if (regular) return true;
        if (!priority || expedited >= ExtraLimit) return false;
        ++expedited;
        return true;
    }
    void observe(uint32_t code, uint64_t now) {
        if (!deadline && (code == 0xdc || code == 0xdd)) deadline = now + FastUs;
    }
};
}
