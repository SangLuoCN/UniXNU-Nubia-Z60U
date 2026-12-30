// SPDX-License-Identifier: BSD-2-Clause-Patent
#pragma once
#include "ZornMigrationDataOverlay26.h"

namespace NXDesktop26 {
using ZornMigrationData::Error;
constexpr unsigned block = 4096;
constexpr unsigned home = 661214, homePages = 778, homeBytes = 3186184;
constexpr unsigned astcStart = 16384, astcBytes = 302 * 656 * 16;
static_assert(astcStart + astcBytes + 8 == homeBytes, "ATX geometry");
struct Stats { uint64_t runs, pages, full, homeReads, homeWrites; };
inline void add(uint64_t &counter, uint64_t n=1) {
    __atomic_fetch_add(&counter,n,__ATOMIC_RELAXED);
}

// K80 DirectDisk staging for populated read-only data. Never cross a RAM
// override or a hole in the persistent bitmap. Caller owns the disk lock.
template<class Ops>
uint64_t transfer(RamSparseDisk &disk, bool write, uint64_t offset, uint64_t bytes,
                  uint8_t *stage, unsigned capacity, Ops &ops, Error &error, Stats &stats) {
    error=Error::None;
    if (!disk.pages || !stage || !capacity || capacity>32 || disk.bytes%block ||
        offset>disk.bytes || bytes>disk.bytes-offset || disk.bytes/block>UINT32_MAX) {
        error=Error::Invalid;
        return 0;
    }
    uint64_t done=0;
    while (done<bytes) {
        const uint32_t index=(offset+done)/block;
        const size_t skip=(offset+done)%block;
        const uint64_t left=bytes-done;
        size_t n=left<block-skip ? left : block-skip;
        uint8_t *page=disk.pages[index];
        const bool fresh=write && !page;
        if (!page) {
            page=stage;
            if (!write && !skip && left>=block && ops.present(index)) {
                unsigned run=1;
                while (run<capacity && run<left/block && !disk.pages[index+run] &&
                       ops.present(index+run)) ++run;
                if (!ops.fetch(index,run,stage)) { error=Error::BaseRead; break; }
                add(stats.runs); add(stats.pages,run);
                n=run*block;
            } else if (write && n==block) {
                add(stats.full);
            } else if (!ops.base(index,stage)) { error=Error::BaseRead; break; }
        }
        // Stage new writes before publication. A short first copy cannot
        // expose uninitialised bytes or replace the previous base page.
        const uint64_t copied=write ? ops.read(done,page+skip,n) : ops.copy(done,page+skip,n);
        if (copied!=n) {
            if (!fresh && copied<n) done+=copied;
            error=Error::ShortCopy; break;
        }
        if (fresh) {
            uint8_t *dst=ops.allocate();
            if (!dst) { error=Error::NoMemory; break; }
            memcpy(dst,stage,block);
            disk.pages[index]=dst;
            disk.resident+=block;
        }
        if (index>=home && index<home+homePages) add(write?stats.homeWrites:stats.homeReads);
        done+=n;
    }
    return done;
}

// The captured Mercury home ATX is a constant white ASTC 4x4 image.
// Preserve the header, trailer, last-page slack, and the entire lock poster.
// Void-extent UNORM16 blocks are valid without running a texture encoder.
inline void tint(uint8_t *bytes, unsigned offset) {
    for (unsigned j=0;j<block;j+=16) {
        unsigned at=offset+j;
        if (at<astcStart || at>=astcStart+astcBytes) continue;
        unsigned i=(at-astcStart)/16, x=i%302, y=i/302;
        int dx=int(x)-80, dy=int(y)-190;
        int light=220*220-dx*dx-dy*dy;
        unsigned glow=light>0 ? unsigned(light)/512 : 0;
        unsigned rgb[3]={12+65*y/656+glow/4,32+glow+34*x/302,83+glow+52*y/656};
        for (unsigned k=0;k<3;++k) bytes[j+8+2*k]=bytes[j+9+2*k]=uint8_t(rgb[k]);
    }
}

// Run before registration, only on the verified RAM3 base. No partial
// fallback can become visible, including on allocation or hash failure.
template<class Ops>
int prepare(RamSparseDisk &disk, uint8_t *stage, unsigned capacity, Ops &ops) {
    if (!disk.pages || !stage || !capacity || capacity>32 || disk.bytes/block<home+homePages)
        return 1;
    for (unsigned j=0;j<homePages;++j)
        if (disk.pages[home+j] || !ops.present(home+j)) return 2;
    unsigned pending=0;
    int error=0;
    while (!error && pending<homePages) {
        unsigned run=homePages-pending;
        if (run>capacity) run=capacity;
        if (!ops.fetch(home+pending,run,stage)) { error=3; break; }
        for (unsigned j=0;j<run;++j) {
            uint8_t *page=ops.allocate();
            if (!page) { error=4; break; }
            memcpy(page,stage+j*block,block);
            const unsigned remaining=homeBytes-pending*block;
            ops.hash(page,remaining<block ? remaining : block);
            disk.pages[home+pending++]=page;
            disk.resident+=block;
        }
    }
    if (!error && !ops.match()) error=5;
    if (error) {
        while (pending) {
            auto &page=disk.pages[home+--pending];
            ops.release(page); page=nullptr; disk.resident-=block;
        }
    } else {
        for (unsigned i=0;i<homePages;++i) tint(disk.pages[home+i],i*block);
    }
    return error;
}
}
