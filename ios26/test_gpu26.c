// Verify the unmodified staging and validation routines against OEM files.
// RAM only. No device I/O.
#include "GpuCodeMemory.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

static unsigned char sqe[HCC_SQE_BYTES];
static unsigned char aqe[HCC_AQE_BYTES];
_Alignas(4096) static unsigned char scratch[HCC_BYTES];

static void read_one(const char *name, unsigned char *out, size_t n) {
    FILE *f = fopen(name, "rb");
    assert(f && fread(out, 1, n, f) == n && fgetc(f) == EOF && !ferror(f));
    fclose(f);
}

int main(int argc, char **argv) {
    assert(argc == 3);
    read_one(argv[1], sqe, sizeof(sqe));
    read_one(argv[2], aqe, sizeof(aqe));
    _Static_assert(sizeof(sqe) - 4 <= 21 * 4096 && sizeof(aqe) - 4 <= 9 * 4096,
                   "OEM code must fit original pages");
    assert(hcc_copy(scratch, sizeof(scratch), sqe, sizeof(sqe), aqe, sizeof(aqe)) == 0);
    assert(memcmp(scratch + HCC_SQE_OFFSET, sqe + 4, sizeof(sqe) - 4) == 0);
    assert(memcmp(scratch + HCC_AQE_OFFSET, aqe + 4, sizeof(aqe) - 4) == 0);
    assert(hcc_firmware(sqe, sizeof(sqe) - 1, 0) != 0);
    assert(hcc_firmware(sqe, 85300, 0) != 0);
    sqe[sizeof(sqe) - 1] ^= 1;
    assert(hcc_firmware(sqe, sizeof(sqe), 0) != 0);
    sqe[sizeof(sqe) - 1] ^= 1;
    aqe[4096] ^= 1;
    assert(hcc_copy(scratch, sizeof(scratch), sqe, sizeof(sqe), aqe, sizeof(aqe)) != 0);
    puts("PASS GPU command processor input staging, exact SQE + AQE readback, truncation and damage "
         "rejected");
}
