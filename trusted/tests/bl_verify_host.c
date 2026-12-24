/* Host harness for bootprobe/bootloader/bl_verify.c: prints the verify result of one slot image. */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>

#include "bl_verify.h"

uint32_t bl_time_us(void)
{
    return 0u;
}

int main(int argc, char **argv)
{
    FILE *f;
    long size;
    uint8_t *buf;
    uint8_t slot;
    size_t capacity;
    struct bl_verify_result res;
    int rc;

    if (argc != 4) {
        fprintf(stderr, "usage: %s IMAGE SLOT(A|B) CAPACITY\n", argv[0]);
        return 2;
    }
    slot = (argv[2][0] == 'A' || argv[2][0] == 'a') ? BL_SLOT_A : BL_SLOT_B;
    capacity = (size_t)strtoul(argv[3], NULL, 0);
    f = fopen(argv[1], "rb");
    if (f == NULL) {
        perror("fopen");
        return 2;
    }
    fseek(f, 0, SEEK_END);
    size = ftell(f);
    fseek(f, 0, SEEK_SET);
    if (size < 0) {
        fclose(f);
        return 2;
    }
    buf = (uint8_t *)malloc((size_t)size + 1u);
    if (buf == NULL) {
        fclose(f);
        return 2;
    }
    if (fread(buf, 1, (size_t)size, f) != (size_t)size) {
        fclose(f);
        free(buf);
        return 2;
    }
    fclose(f);
    rc = bl_verify_mem(buf, capacity, slot, &res);
    printf("rc=%d result_rc=%d payload=%u version=%u\n", rc, res.rc, res.payload_size,
           res.image_version);
    free(buf);
    return 0;
}
