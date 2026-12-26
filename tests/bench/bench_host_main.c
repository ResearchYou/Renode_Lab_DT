/* Runs trusted/bench/src/main.c's loop on the host for the equality test. */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>

int bench_firmware_main(void);
const uint8_t *qn_bench_host_data;

void qn_bench_sleep(void)
{
    fflush(stdout);
    exit(0);
}

int main(int argc, char **argv)
{
    FILE *f;
    long n;
    uint8_t *buf;

    if (argc != 2) {
        return 2;
    }
    f = fopen(argv[1], "rb");
    if (f == NULL) {
        return 2;
    }
    fseek(f, 0, SEEK_END);
    n = ftell(f);
    fseek(f, 0, SEEK_SET);
    buf = malloc((size_t)n);
    if (buf == NULL || fread(buf, 1, (size_t)n, f) != (size_t)n) {
        return 2;
    }
    fclose(f);
    qn_bench_host_data = buf;
    bench_firmware_main();
    return 0;
}
