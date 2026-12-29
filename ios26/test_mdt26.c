// Host-only structural validation using the exact QcomMdt implementation.
#include "QcomMdt.h"
#include <stdio.h>
#include <stdlib.h>
#include <assert.h>
static int read_file(void *p, uint64_t at, void *dst, size_t len) {
    FILE *f = p;
    return fseek(f, at, SEEK_SET) || fread(dst, 1, len, f) != len;
}
int main(int argc, char **argv) {
    assert(argc == 3);
    for (int i = 1; i <= 2; i++) {
        FILE *f = fopen(argv[i], "rb");
        assert(f && !fseek(f, 0, SEEK_END));
        long bytes = ftell(f);
        assert(bytes > 0);
        QcomMdtImage im = {0};
        assert(!qcom_mdt_parse(&im, bytes, read_file, f));
        uint64_t cap = i == 1 ? 0x2000 : 0x800000, base = i == 1 ? 0x9b09a000 : 0x9bb00000;
        unsigned char meta[8192];
        assert(qcom_mdt_metadata_size(&im) == (i == 1 ? 4044 : 5564));
        assert(!qcom_mdt_metadata(&im, read_file, f, meta, sizeof(meta)));
        assert(im.relocatable && qcom_mdt_span(&im) <= cap);
        unsigned loads = 0;
        for (unsigned j = 0; j < im.count; j++) {
            const QcomMdtSegment *s = &im.segment[j];
            if (!s->load) continue;
            uint64_t offset;
            assert(!qcom_mdt_place(&im, j, base, cap, &offset));
            assert(offset < cap && s->memory_size <= cap - offset);
            assert(s->file_offset <= (uint64_t)bytes &&
                   s->file_size <= (uint64_t)bytes - s->file_offset);
            ++loads;
        }
        assert(loads);
        printf("%s bytes=%ld headers=%u loads=%u metadata=%llu span=%llu capacity=%llu\n",
               i == 1 ? "ZAP" : "Iris", bytes, im.count, loads,
               (unsigned long long)qcom_mdt_metadata_size(&im), (unsigned long long)qcom_mdt_span(&im),
               (unsigned long long)cap);
        fclose(f);
    }
    return 0;
}
