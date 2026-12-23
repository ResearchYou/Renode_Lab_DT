/* Host native gate for the temporary fake_ch seed (no reference firmware in the image). */
#include <stdint.h>
#include <stdio.h>

#include "pg_frame.h"
#include "pg_safety.h"

static int fails;
static int passes;

static void check(const char *name, int ok)
{
    if (ok) {
        passes++;
        printf("PASS %s\n", name);
    } else {
        fails++;
        printf("FAIL %s\n", name);
    }
}

int main(void)
{
    const uint8_t s[] = "123456789";
    struct pg_input_pdu in = {.seq = 7u, .inputs = 0x2A5Fu, .io_status = 1u};
    struct pg_input_pdu out = {0};
    uint8_t buf[PG_INPUT_LEN];

    check("crc16 check value 0x29B1", pg_crc16(s, 9u) == 0x29B1u);
    check("crc32 with connection id 0 is 0x22896B0A",
          pg_crc32_conn(0u, s, 9u) == 0x22896B0Au);
    check("crc32 depends on the connection id",
          pg_crc32_conn(PG_CONN_IO_A, s, 9u) != pg_crc32_conn(PG_CONN_IO_B, s, 9u));
    pg_input_pack(&in, PG_CONN_IO_A, buf);
    check("INPUT PDU round trip",
          pg_input_unpack(buf, PG_INPUT_LEN, PG_CONN_IO_A, &out) && out.seq == 7u
              && out.inputs == 0x2A5Fu && out.io_status == 1u);
    check("INPUT PDU rejects another connection id",
          !pg_input_unpack(buf, PG_INPUT_LEN, PG_CONN_IO_B, &out));
    printf("SUMMARY pass=%d fail=%d\n", passes, fails);
    return fails ? 1 : 0;
}
