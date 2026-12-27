/* Host-only validation. The original K80 reader runs in its read-only mode.
 * Neither booting, signing nor changing the input image is involved. */
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include "DarwinPacFixups.h"
int main(int argc, char **argv)
{
    if (argc != 3) return 64;
    FILE *f = fopen(argv[1], "rb");
    if (!f || fseek(f, 0, SEEK_END)) return 65;
    long size = ftell(f);
    if (size < 32 || size > (256L << 20)) return 66;
    rewind(f);
    unsigned char *data = malloc((size_t)size);
    if (!data || fread(data, 1, (size_t)size, f) != (size_t)size) return 67;
    fclose(f);
    DpaReport report = {0};
    int result = DpaProcess(data, size, strtoull(argv[2], NULL, 0),
                            256ULL << 20, NULL, NULL, NULL, &report);
    free(data);
    printf("DarwinBoot26 validation status=%d\n", result);
    return result;
}
