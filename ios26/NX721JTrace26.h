// R6 wire format. All integer fields are little-endian. One independent frame per 4 KiB.
// No pointers, data buffers or process arguments leave the kernel.
#pragma once
#include <stdint.h>
#include <string.h>

namespace NxTrace {
constexpr uint32_t Base = 122167040;  // LUN 0, aligned 57 GiB into unixnu
constexpr uint32_t Count = 512;
constexpr uint32_t Capacity = 125;
constexpr uint32_t MaxEvents = 8192;
struct Event {
    uint64_t timeUs;
    uint32_t code;
    int32_t error;
    uint64_t a, b;
};
struct Frame {
    char magic[8];
    uint8_t trial[16];
    uint32_t slot, count, first, previous, dropped, flags;
    uint64_t timeUs, lba;
    Event events[Capacity];
    char complete[8];
    uint32_t inverseSlot, inverseCount;
    uint64_t total;
    uint32_t reserved, checksum;
};
static_assert(sizeof(Event)==32 && sizeof(Frame)==4096);
static_assert(__builtin_offsetof(Frame,events)==64 && __builtin_offsetof(Frame,checksum)==4092);

inline uint32_t crc(const uint8_t *bytes, unsigned length) {
    uint32_t v=~0u;
    for (unsigned i=0; i<length; ++i) {
        v ^= bytes[i];
        for (unsigned j=0; j<8; ++j) v=(v>>1) ^ (0xedb88320u & (0u-(v&1u)));
    }
    return ~v;
}

inline void seal(Frame &f, const uint8_t id[16]) {
    memcpy(f.magic,"NX6LOG01",8);
    memcpy(f.trial,id,16);
    memcpy(f.complete,"NX6DONE1",8);
    f.lba=uint64_t(Base)+f.slot;
    f.inverseSlot=~f.slot;
    f.inverseCount=~f.count;
    f.total=uint64_t(f.first)+f.count;
    f.checksum=crc(reinterpret_cast<const uint8_t *>(&f),4092);
}

inline bool valid(const Frame &f, const uint8_t id[16], uint32_t slot, uint32_t first, uint32_t prev) {
    return slot<Count && f.slot==slot && f.lba==uint64_t(Base)+slot &&
        f.first==first && f.previous==prev && f.count<=Capacity &&
        f.total==uint64_t(first)+f.count && f.total<=MaxEvents &&
        f.inverseCount==~f.count && f.inverseSlot==~slot && !f.reserved &&
        !(f.flags & ~3u) && !memcmp(f.trial,id,16) && !memcmp(f.complete,"NX6DONE1",8) &&
        !memcmp(f.magic,"NX6LOG01",8) &&
        f.checksum==crc(reinterpret_cast<const uint8_t *>(&f),4092);
}

// Match the complete outgoing UPIU, including LUN, length and FUA, in the
// critical section of one exact sequential command. No path accepts an offset.
inline void cdb(uint8_t out[10], uint32_t slot) {
    uint32_t b=Base+slot;
    uint8_t c[10]={0x2a,8,uint8_t(b>>24),uint8_t(b>>16),uint8_t(b>>8),uint8_t(b),0,0,1,0};
    memcpy(out,c,sizeof(c));
}
inline bool allow(const uint8_t *packet, unsigned direction, uint32_t bytes,
                  bool issued, uint32_t slot) {
    if (!issued || slot>=Count || !packet || direction!=1 || bytes!=4096) return false;
    uint8_t want[32]={1,0x20};
    want[14]=16;
    cdb(want+16,slot);
    return !memcmp(packet,want,32);
}
}
