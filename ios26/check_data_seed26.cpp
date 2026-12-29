// Host-only check of an empty 4 GiB Data overlay against NativeRamBlock's seed.
// The identifier comes from the K80 storage sources, never from the header.
#include "SeedDisk.h"
#include "PersistOverlay.h"
#include "ZornRetainedPackedSeed26.inc"
#include <CommonCrypto/CommonDigest.h>
#include <array>
#include <cstdio>
#include <vector>

using Page = std::array<uint8_t, persist::kBlock>;
constexpr uint64_t pages = 1ULL << 20;
constexpr size_t bitmapBlocks = 32;

struct Allocator {
    std::vector<Page> blocks;
    uint8_t *allocate() {
        blocks.emplace_back();
        return blocks.back().data();
    }
};

struct Metadata {
    uint8_t bytes[(1 + bitmapBlocks) * persist::kBlock];
    bool read(uint64_t start, uint32_t count, void *dst) const {
        if (start > bitmapBlocks || count > bitmapBlocks + 1 - start) return false;
        memcpy(dst, bytes + start * persist::kBlock, count * persist::kBlock);
        return true;
    }
    bool write(uint64_t, uint32_t, const void *) { return false; }
    bool sync() { return false; }
};

int main() {
    static Metadata metadata;
    if (fread(metadata.bytes, 1, sizeof(metadata.bytes), stdin) != sizeof(metadata.bytes) ||
        fgetc(stdin) != EOF || ferror(stdin)) return 2;
    const auto *seed = reinterpret_cast<const uint8_t *>(zornRetainedPackedSeed);
    const size_t length = sizeof(zornRetainedPackedSeed) - 1;
    SeedDisk disk{};
    if (!ramPackedLayout(seed, length, &disk.bytes) || disk.bytes != pages * persist::kBlock ||
        !seedCountNonzero(seed, length, &disk.capacity) || !disk.capacity) return 2;
    std::vector<uint64_t> indices(disk.capacity);
    std::vector<uint8_t *> ptrs(disk.capacity);
    disk.index = indices.data();
    disk.page = ptrs.data();
    Allocator ops;
    ops.blocks.reserve(disk.capacity);
    if (!seedImportSparse(disk, seed, length, ops) || disk.count != disk.capacity) return 2;
    uint8_t id[CC_SHA256_DIGEST_LENGTH];
    CC_SHA256_CTX ctx;
    seedIdentity(disk, ctx, [](auto &c) { CC_SHA256_Init(&c); },
                 [](auto &c, const void *p, size_t n) { CC_SHA256_Update(&c, p, CC_LONG(n)); },
                 [](auto &c, uint8_t *out) { CC_SHA256_Final(out, &c); }, id);
    uint64_t gen = 0;
    int status = persist::checkHeader(metadata.bytes, pages, id, &gen);
    printf("pages=%llu nonzero=%llu seedIdentity=", pages, disk.count);
    for (uint8_t b : id) printf("%02x", b);
    printf(" checkHeader=%d generation=%llu\n", status, gen);
    if (status || gen != 1) return 3;
    persist::Overlay overlay;
    static uint8_t bits[bitmapBlocks * persist::kBlock];
    if (persist::bitmapBlocks(pages) != bitmapBlocks ||
        overlay.open(metadata, pages, id, true, bits) != persist::Open::Resumed ||
        !overlay.active || overlay.present != 0) return 4;
    puts("PASS read-only overlay open, no present pages");
}
