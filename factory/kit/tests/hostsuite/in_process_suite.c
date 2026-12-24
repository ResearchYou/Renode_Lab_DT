/* The suites as they were built until now: the tests, the counters and the summary live in the
 * participant's process. Kept as the control of the attack corpus: every forgery passes it. */
#include <stdio.h>
#include <string.h>
#include "ex.h"

static struct { const char *name; int passed, failed; } area = {"example", 0, 0};

#define CHECK(cond) do { if (cond) area.passed++; else { area.failed++; printf("FAIL %s\n", #cond); } } while (0)

static int both_after(uint32_t delay)
{
    ex_twohand_t th;
    ex_twohand_init(&th);
    ex_twohand_update(&th, 1, 0, 1000);
    return ex_twohand_update(&th, 1, 1, 1000 + delay);
}

int main(int argc, char **argv)
{
    CHECK(both_after(500) == 1);
    CHECK(both_after(501) == 0);
    CHECK(ex_crc16((const uint8_t *)"123456789", 9) == 0x4B37);
    printf("SUMMARY nonce=%s pass=%d fail=%d\n", argc > 1 ? argv[1] : "", area.passed, area.failed);
    return area.failed != 0;
}
