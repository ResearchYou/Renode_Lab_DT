/* Print the codec bytes for the pytest vector comparison (tests/test_vectors.py).
 *
 * Usage: ./codec_dump
 * One line per vector: "<kind> <conn_id> <seq> <hex bytes>", for INPUT, OUTPUT and XSTATE on
 * every connection, at seq 0, 1 and 65535.
 */
#include <stdint.h>
#include <stdio.h>

#include "pg_codec.h"

static void print_hex(const char *kind, uint32_t conn_id, uint16_t seq, const uint8_t *buf,
                      size_t len)
{
    printf("%s %08x %u ", kind, conn_id, seq);
    for (size_t i = 0; i < len; i++) {
        printf("%02x", buf[i]);
    }
    printf("\n");
}

int main(void)
{
    static const uint32_t conns[] = {PG_CONN_IO_A, PG_CONN_IO_B, PG_CONN_A_IO,
                                     PG_CONN_B_IO, PG_CONN_A_B,  PG_CONN_B_A};
    static const uint16_t seqs[] = {0u, 1u, 65535u};

    for (size_t c = 0; c < sizeof(conns) / sizeof(conns[0]); c++) {
        for (size_t s = 0; s < sizeof(seqs) / sizeof(seqs[0]); s++) {
            uint8_t buf[PG_XSTATE_LEN];

            struct pg_input in = {seqs[s], 0x2A5Fu, 0x01u};
            pg_input_build(&in, conns[c], buf);
            print_hex("INPUT", conns[c], seqs[s], buf, PG_INPUT_LEN);

            struct pg_output out = {seqs[s], 0x05u, PG_ST_IDLE};
            pg_output_build(&out, conns[c], buf);
            print_hex("OUTPUT", conns[c], seqs[s], buf, PG_OUTPUT_LEN);

            struct pg_xstate xs = {seqs[s], 0x2A5Fu, PG_ST_CLOSING, 0x01u, 0x0102u};
            pg_xstate_build(&xs, conns[c], buf);
            print_hex("XSTATE", conns[c], seqs[s], buf, PG_XSTATE_LEN);
        }
    }
    return 0;
}