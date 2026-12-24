/* Host unit tests for the reference BMU framing (TODO 1) and chain master (TODO 2).
 *
 * usage: ./test_bms
 * Prints PASS/FAIL per check and exits 0 only when every check passes.
 */
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include "chain.h"

/* The chain master's seam: fake time and a fake wire driven by the test. */
static uint32_t fake_ms;
static uint8_t wire[8][CHAIN_MAX_FRAME];
static size_t wire_len[8];
static size_t wire_head, wire_tail;
static bool answer_enabled;
static uint8_t auto_count = 4;
static uint8_t auto_addr_at_take;
static bool auto_taken;

uint32_t chain_test_now_ms(void)
{
    return fake_ms;
}

void chain_test_delay_ms(uint32_t ms)
{
    fake_ms += ms;
}

size_t chain_test_recv(uint8_t *buf, size_t cap);

static void wire_push(const uint8_t *f, size_t n)
{
    if (wire_tail < 8 && n <= CHAIN_MAX_FRAME) {
        memcpy(wire[wire_tail], f, n);
        wire_len[wire_tail] = n;
        wire_tail++;
    }
}

void chain_test_send(const uint8_t *f, size_t n)
{
    struct chain_frame fr;

    if (frame_parse(f, n, &fr) != 0 || !answer_enabled) {
        return;
    }
    if (fr.cmd == CHAIN_CMD_AUTO_ADDRESS && fr.payload_len == 1 && fr.payload[0] == 1) {
        /* Each unaddressed CMU takes the next address; the last one reports the count. */
        auto_addr_at_take = fr.payload[0];
        auto_taken = true;
        if (auto_count > 0) {
            uint8_t rsp[CHAIN_MAX_FRAME];
            size_t rl = frame_build((uint8_t)(CHAIN_RSP_FLAG | fr.cmd), auto_count, &auto_count, 1,
                                    rsp);

            wire_push(rsp, rl);
        }
    } else if (fr.cmd == CHAIN_CMD_PING && fr.payload_len == 1) {
        uint8_t rsp[CHAIN_MAX_FRAME];
        uint8_t counter = (uint8_t)(fr.payload[0] + fr.addr);
        size_t rl = frame_build((uint8_t)(CHAIN_RSP_FLAG | fr.cmd), fr.addr, &counter, 1, rsp);

        wire_push(rsp, rl);
    } else if (fr.cmd == CHAIN_CMD_READ_ONE && fr.addr == 3) {
        /* A wrong CRC: the chain master must drop it and wait for the timeout. */
        uint8_t rsp[CHAIN_MAX_FRAME];
        uint8_t code = 0;
        size_t rl = frame_build((uint8_t)(CHAIN_RSP_FLAG | fr.cmd), fr.addr, &code, 1, rsp);

        rsp[rl - 1] ^= 0x01;
        wire_push(rsp, rl);
    } else if (fr.cmd == CHAIN_CMD_READ_ONE) {
        uint8_t rsp[CHAIN_MAX_FRAME];
        uint8_t err = CHAIN_ERR_NOT_ADDRESSED;
        size_t rl = frame_build_error(fr.cmd, fr.addr, err, rsp);

        wire_push(rsp, rl);
    } else if (fr.cmd == CHAIN_CMD_READ_ALL && fr.addr == 0) {
        /* Two 15-byte records (addr 2 and 1) would need a shunt record for 1; send one
         * 15-byte record from module 2 to keep the fake simple. */
        uint8_t rec[CHAIN_RECORD_LEN] = {2, 7, 0x0D, 0x1C, 0x0D, 0x1D, 0x0D, 0x1E,
                                         0x0D, 0x1F, 0xFF, 0xF1, 0x00, 0x0A, 0x01};
        uint8_t rsp[CHAIN_MAX_FRAME];
        size_t rl = frame_build((uint8_t)(CHAIN_RSP_FLAG | fr.cmd), 1, rec, sizeof(rec), rsp);

        wire_push(rsp, rl);
    }
}

size_t chain_test_recv(uint8_t *buf, size_t cap)
{
    if (wire_head < wire_tail) {
        size_t n = wire_len[wire_head];

        if (n <= cap) {
            memcpy(buf, wire[wire_head], n);
            wire_head++;
            return n;
        }
    }
    return 0;
}

/* ---- checks ----------------------------------------------------------------------------- */

#include "test_common.h"

int t_failures;
int t_passes;
const char *t_current;

static uint8_t frame[CHAIN_MAX_FRAME + 1u];
static struct chain_frame parsed;

static void crc_check_value(void)
{
    static const uint8_t check[] = "123456789";

    CHECK_EQ(crc16_ccitt(check, 9), 0x29B1);
    PASS();
}

static void crc_empty_and_null(void)
{
    CHECK_EQ(crc16_ccitt(NULL, 0), 0xFFFF);
    CHECK_EQ(crc16_ccitt((const uint8_t *)"", 0), 0xFFFF);
    PASS();
}

static void crc_single_zero_byte(void)
{
    const uint8_t a[1] = {0x00};

    CHECK_EQ(crc16_ccitt(a, 1), 0xE1F0);
    CHECK_EQ(crc16_ccitt(a, 1) ^ 0xFFFF, 0x1E0F);
    PASS();
}

static void crc_four_bytes(void)
{
    const uint8_t b[4] = {0xDE, 0xAD, 0xBE, 0xEF};

    CHECK_EQ(crc16_ccitt(b, 4), 0x4097);
    PASS();
}

static void frame_build_layout(void)
{
    const uint8_t payload[3] = {0x11, 0x22, 0x33};
    size_t n = frame_build(CHAIN_CMD_READ_ONE, 2, payload, 3, frame);

    CHECK_EQ(n, 9);
    CHECK_EQ(frame[0], 0xA5);
    CHECK_EQ(frame[1], 5);
    CHECK_EQ(frame[2], CHAIN_CMD_READ_ONE);
    CHECK_EQ(frame[3], 2);
    CHECK_EQ(frame[4], 0x11);
    CHECK_EQ(frame[5], 0x22);
    CHECK_EQ(frame[6], 0x33);
    CHECK_EQ(frame[7], 0x3B);
    CHECK_EQ(frame[8], 0x98);
    PASS();
}

static void frame_round_trip_small(void)
{
    const uint8_t payload[5] = {1, 2, 3, 4, 5};
    size_t n = frame_build(CHAIN_CMD_SET_BALANCE, 4, payload, 2, frame);

    CHECK_EQ(n, CHAIN_OVERHEAD + 2);
    CHECK_EQ(frame_parse(frame, n, &parsed), 0);
    CHECK_EQ(parsed.cmd, CHAIN_CMD_SET_BALANCE);
    CHECK_EQ(parsed.addr, 4);
    CHECK_EQ(parsed.payload_len, 2);
    CHECK(memcmp(parsed.payload, payload, 2) == 0);
    PASS();
}

static void frame_round_trip_empty_and_max(void)
{
    uint8_t payload[CHAIN_MAX_PAYLOAD];
    size_t n;

    for (size_t i = 0; i < sizeof(payload); i++) {
        payload[i] = (uint8_t)(i * 7u + 1u);
    }
    n = frame_build(CHAIN_CMD_SNAPSHOT, 0, NULL, 0, frame);
    CHECK_EQ(n, CHAIN_OVERHEAD);
    CHECK_EQ(frame_parse(frame, n, &parsed), 0);
    CHECK_EQ(parsed.payload_len, 0);
    n = frame_build(CHAIN_CMD_READ_ALL, 0, payload, sizeof(payload), frame);
    CHECK_EQ(n, CHAIN_MAX_FRAME);
    CHECK_EQ(frame_parse(frame, n, NULL), 0);
    PASS();
}

static void frame_error_sync(void)
{
    const uint8_t bad0[1] = {0x00};
    const uint8_t bad1[4] = {0xA4, 2, 1, 0};

    CHECK_EQ(frame_parse(bad0, 1, &parsed), CHAIN_ERR_SYNC);
    CHECK_EQ(frame_parse(bad1, 4, &parsed), CHAIN_ERR_SYNC);
    CHECK_EQ(frame_parse(frame, 0, &parsed), CHAIN_ERR_SYNC);
    PASS();
}

static void frame_error_short(void)
{
    size_t n = frame_build(CHAIN_CMD_PING, 1, (const uint8_t[]){1}, 1, frame);

    CHECK_EQ(frame_parse(frame, 1, &parsed), CHAIN_ERR_SHORT);
    CHECK_EQ(frame_parse(frame, 2, &parsed), CHAIN_ERR_SHORT);
    CHECK_EQ(frame_parse(frame, n - 1, &parsed), CHAIN_ERR_SHORT);
    CHECK_EQ(frame_parse(frame, n, &parsed), 0);
    PASS();
}

static void frame_error_len_small(void)
{
    uint8_t f[CHAIN_MAX_FRAME];

    f[0] = CHAIN_SYNC;
    f[1] = 1; /* len < CHAIN_MIN_LEN */
    CHECK_EQ(frame_parse(f, 6, &parsed), CHAIN_ERR_LEN);
    PASS();
}

static void frame_error_len_large(void)
{
    uint8_t f[CHAIN_MAX_FRAME];

    f[0] = CHAIN_SYNC;
    f[1] = (uint8_t)(CHAIN_MIN_LEN + CHAIN_MAX_PAYLOAD + 1u);
    CHECK_EQ(frame_parse(f, 6, &parsed), CHAIN_ERR_LEN);
    PASS();
}

static void frame_error_crc_flipped_bit(void)
{
    size_t n = frame_build(CHAIN_CMD_PING, 1, (const uint8_t[]){1}, 1, frame);

    frame[n - 1] ^= 0x01;
    CHECK_EQ(frame_parse(frame, n, &parsed), CHAIN_ERR_CRC);
    PASS();
}

static void frame_error_crc_covered_addr(void)
{
    size_t n = frame_build(CHAIN_CMD_PING, 1, (const uint8_t[]){1}, 1, frame);

    frame[3] ^= 0x80; /* addr is covered by the CRC */
    CHECK_EQ(frame_parse(frame, n, &parsed), CHAIN_ERR_CRC);
    frame[3] ^= 0x80;
    CHECK_EQ(frame_parse(frame, n, &parsed), 0);
    PASS();
}

static void frame_error_trailing_byte(void)
{
    size_t n = frame_build(CHAIN_CMD_PING, 1, (const uint8_t[]){1}, 1, frame);

    frame[n] = 0x55;
    CHECK_EQ(frame_parse(frame, n + 1, &parsed), CHAIN_ERR_CRC);
    PASS();
}

static void frame_error_answer_is_0xc0_cmd(void)
{
    size_t n = frame_build_error(CHAIN_CMD_READ_ONE, 2, CHAIN_ERR_NOT_ADDRESSED, frame);

    CHECK_EQ(n, 7);
    CHECK_EQ(frame[2], 0xC4);
    CHECK_EQ(frame[3], 2);
    CHECK_EQ(frame[4], 0x03);
    CHECK_EQ(frame_parse(frame, n, &parsed), 0);
    CHECK_EQ(parsed.cmd & 0xC0u, 0xC0u);
    CHECK_EQ(parsed.cmd & 0x3Fu, CHAIN_CMD_READ_ONE);
    PASS();
}

static void frame_answer_bit_for_every_cmd(void)
{
    for (uint8_t cmd = CHAIN_CMD_AUTO_ADDRESS; cmd <= CHAIN_CMD_PING; cmd++) {
        size_t n = frame_build_error(cmd, 1, CHAIN_ERR_BAD_PAYLOAD, frame);

        CHECK_EQ(frame[2], (uint8_t)(0xC0u | cmd));
        CHECK_EQ(frame_parse(frame, n, &parsed), 0);
    }
    PASS();
}

static void record_decode_15(void)
{
    const uint8_t b[15] = {2, 0x7B, 0x0D, 0x1C, 0x0D, 0x1D, 0x0D, 0x1E, 0x0D, 0x1F,
                           0xFF, 0xF1, 0x00, 0x0A, 0x03};
    struct chain_record r;

    memset(&r, 0xAA, sizeof(r));
    CHECK_EQ(chain_rec_decode(b, sizeof(b), &r), 0);
    CHECK_EQ(r.addr, 2);
    CHECK_EQ(r.seq, 0x7B);
    CHECK_EQ(r.mv[0], 0x0D1C);
    CHECK_EQ(r.mv[3], 0x0D1F);
    CHECK_EQ(r.ddegc[0], -15);
    CHECK_EQ(r.ddegc[1], 10);
    CHECK_EQ(r.status, 0x03);
    CHECK_EQ(r.pack_da, 0);
    CHECK_EQ(r.pack_10mv, 0);
    PASS();
}

static void record_decode_19(void)
{
    const uint8_t b[19] = {1, 0xFF, 0x0D, 0x1C, 0x0D, 0x1C, 0x0D, 0x1C, 0x0D, 0x1C,
                           0x00, 0xFA, 0x00, 0xFB, 0x01, 0xFF, 0xF6, 0x1F, 0x40};
    struct chain_record r;

    CHECK_EQ(chain_rec_decode(b, sizeof(b), &r), 0);
    CHECK_EQ(r.addr, 1);
    CHECK_EQ(r.seq, 255);
    CHECK_EQ(r.mv[0], 0x0D1C);
    CHECK_EQ(r.ddegc[0], 250);
    CHECK_EQ(r.ddegc[1], 251);
    CHECK_EQ(r.status, 0x01);
    CHECK_EQ(r.pack_da, -10);
    CHECK_EQ(r.pack_10mv, 8000);
    PASS();
}

static void record_decode_bad_len(void)
{
    const uint8_t b[19] = {0};
    struct chain_record r;

    CHECK_EQ(chain_rec_decode(b, 14, &r), CHAIN_ERR_LEN);
    CHECK_EQ(chain_rec_decode(b, 16, &r), CHAIN_ERR_LEN);
    CHECK_EQ(chain_rec_decode(b, 0, &r), CHAIN_ERR_LEN);
    PASS();
}

static void reset_wire(void)
{
    memset(wire_len, 0, sizeof(wire_len));
    wire_head = 0;
    wire_tail = 0;
    fake_ms = 0;
    answer_enabled = true;
    auto_count = 4;
    auto_addr_at_take = 0;
    auto_taken = false;
}

static void chain_auto_address_returns_count(void)
{
    reset_wire();
    CHECK_EQ(chain_auto_address(), 4);
    CHECK_EQ(wire_tail, 1);
    CHECK(auto_taken);
    CHECK_EQ(auto_addr_at_take, 1);
    PASS();
}

static void chain_auto_address_retries_and_timeout(void)
{
    reset_wire();
    answer_enabled = false;
    CHECK_EQ(chain_auto_address(), 0);
    /* three attempts, each waiting the 4-module timeout of 3 + 4 * 5 ms */
    CHECK_EQ(fake_ms, 3u * (3u + 4u * 5u));
    PASS();
}

static void chain_auto_address_number_from_chain(void)
{
    reset_wire();
    auto_count = 2;
    CHECK_EQ(chain_auto_address(), 2);
    PASS();
}

static void chain_transact_ping_counter(void)
{
    uint8_t hop = 0;
    uint8_t buf[8];
    struct chain_frame rsp;

    reset_wire();
    CHECK_EQ(chain_transact(CHAIN_CMD_PING, 3, &hop, 1, 2, &rsp, buf, sizeof(buf)), 0);
    CHECK_EQ(rsp.cmd, 0x86);
    CHECK_EQ(rsp.addr, 3);
    CHECK_EQ(rsp.payload_len, 1);
    CHECK_EQ(rsp.payload[0], 3);
    CHECK_EQ(chain_transact(CHAIN_CMD_PING, 4, &hop, 1, 2, &rsp, buf, sizeof(buf)), 0);
    CHECK_EQ(rsp.payload[0], 4);
    PASS();
}

static void chain_transact_drops_bad_crc_answer(void)
{
    uint8_t buf[8];
    struct chain_frame rsp;

    reset_wire();
    /* the fake answers READ_ONE 3 with a bad CRC, then READ_ONE 2 with the error answer */
    CHECK(chain_transact(CHAIN_CMD_READ_ONE, 3, NULL, 0, 0, &rsp, buf, sizeof(buf)) < 0);
    CHECK_EQ(fake_ms, 3u + 3u * 5u);
    CHECK_EQ(chain_transact(CHAIN_CMD_READ_ONE, 2, NULL, 0, 0, &rsp, buf, sizeof(buf)), 0);
    CHECK_EQ(rsp.cmd, 0xC4);
    PASS();
}

static void chain_transact_keeps_error_answer(void)
{
    uint8_t buf[8];
    struct chain_frame rsp;

    reset_wire();
    CHECK_EQ(chain_transact(CHAIN_CMD_READ_ONE, 2, NULL, 0, 0, &rsp, buf, sizeof(buf)), 0);
    CHECK_EQ(rsp.cmd, 0xC4);
    CHECK_EQ(rsp.payload_len, 1);
    CHECK_EQ(rsp.payload[0], CHAIN_ERR_NOT_ADDRESSED);
    PASS();
}

static void chain_transact_read_all_record(void)
{
    uint8_t buf[CHAIN_MAX_FRAME];
    struct chain_frame rsp;
    struct chain_record r;

    reset_wire();
    CHECK_EQ(chain_transact(CHAIN_CMD_READ_ALL, 0, NULL, 0, 0, &rsp, buf, sizeof(buf)), 0);
    CHECK_EQ(rsp.cmd, 0x83);
    CHECK_EQ(rsp.payload_len, CHAIN_RECORD_LEN);
    CHECK_EQ(chain_rec_decode(rsp.payload, rsp.payload_len, &r), 0);
    CHECK_EQ(r.addr, 2);
    CHECK_EQ(r.seq, 7);
    CHECK_EQ(r.mv[0], 0x0D1C);
    PASS();
}

static void chain_transact_timeout_is_negative(void)
{
    uint8_t hop = 0;
    uint8_t buf[8];
    struct chain_frame rsp;

    reset_wire();
    answer_enabled = false;
    CHECK(chain_transact(CHAIN_CMD_PING, 2, &hop, 1, 0, &rsp, buf, sizeof(buf)) < 0);
    CHECK_EQ(fake_ms, 3u + 2u * 5u);
    PASS();
}

static void chain_transact_timeout_scales_with_addr(void)
{
    uint8_t buf[8];
    struct chain_frame rsp;

    reset_wire();
    answer_enabled = false;
    (void)chain_transact(CHAIN_CMD_READ_ONE, 1, NULL, 0, 0, &rsp, buf, sizeof(buf));
    uint32_t t1 = fake_ms;

    fake_ms = 0;
    (void)chain_transact(CHAIN_CMD_READ_ONE, 4, NULL, 0, 0, &rsp, buf, sizeof(buf));
    CHECK(fake_ms > t1);
    CHECK_EQ(fake_ms - t1, 3u * 5u);
    PASS();
}

static void chain_transact_retries_count(void)
{
    uint8_t hop = 0;
    uint8_t buf[8];
    struct chain_frame rsp;

    reset_wire();
    answer_enabled = false;
    CHECK(chain_transact(CHAIN_CMD_PING, 2, &hop, 1, 2, &rsp, buf, sizeof(buf)) < 0);
    /* first attempt + 2 retries, each waiting the 2-hop timeout */
    CHECK_EQ(fake_ms, 3u * (3u + 2u * 5u));
    PASS();
}

/* The protocol core (TODOs 5-8): test_proto.c is linked into this binary as its own check
 * list, run from main() after the chain checks. */
extern int proto_run_checks(void);

struct check {
    const char *name;
    void (*fn)(void);
};

int main(void)
{
    static const struct check checks[] = {
        {"crc_check_value", crc_check_value},
        {"crc_empty_and_null", crc_empty_and_null},
        {"crc_single_zero_byte", crc_single_zero_byte},
        {"crc_four_bytes", crc_four_bytes},
        {"frame_build_layout", frame_build_layout},
        {"frame_round_trip_small", frame_round_trip_small},
        {"frame_round_trip_empty_and_max", frame_round_trip_empty_and_max},
        {"frame_error_sync", frame_error_sync},
        {"frame_error_short", frame_error_short},
        {"frame_error_len_small", frame_error_len_small},
        {"frame_error_len_large", frame_error_len_large},
        {"frame_error_crc_flipped_bit", frame_error_crc_flipped_bit},
        {"frame_error_crc_covered_addr", frame_error_crc_covered_addr},
        {"frame_error_trailing_byte", frame_error_trailing_byte},
        {"frame_error_answer_is_0xc0_cmd", frame_error_answer_is_0xc0_cmd},
        {"frame_answer_bit_for_every_cmd", frame_answer_bit_for_every_cmd},
        {"record_decode_15", record_decode_15},
        {"record_decode_19", record_decode_19},
        {"record_decode_bad_len", record_decode_bad_len},
        {"chain_auto_address_returns_count", chain_auto_address_returns_count},
        {"chain_auto_address_retries_and_timeout", chain_auto_address_retries_and_timeout},
        {"chain_auto_address_number_from_chain", chain_auto_address_number_from_chain},
        {"chain_transact_ping_counter", chain_transact_ping_counter},
        {"chain_transact_drops_bad_crc_answer", chain_transact_drops_bad_crc_answer},
        {"chain_transact_keeps_error_answer", chain_transact_keeps_error_answer},
        {"chain_transact_read_all_record", chain_transact_read_all_record},
        {"chain_transact_timeout_is_negative", chain_transact_timeout_is_negative},
        {"chain_transact_timeout_scales_with_addr", chain_transact_timeout_scales_with_addr},
        {"chain_transact_retries_count", chain_transact_retries_count},
    };

    for (size_t i = 0; i < sizeof(checks) / sizeof(checks[0]); i++) {
        t_current = checks[i].name;
        checks[i].fn();
    }
    {
        int proto_fail = proto_run_checks();

        t_failures += proto_fail;
    }
    printf("checks: %d passed, %d failed\n", t_passes, t_failures);
    return t_failures == 0 && t_passes >= 90 ? 0 : 1;
}