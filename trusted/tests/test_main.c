/* Host unit tests for the trusted HALO library.
 *
 * usage: ./test_main [name-substring]
 * Prints PASS name / FAIL name: why (with the values involved) and exits 1 if any test fails.
 */
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

void __cxa_dummy(void) {}

#include "../common/halo_atmo.h"
#include "../common/halo_frame.h"
#include "../common/halo_msgs.h"
#include "../common/halo_params.h"
#include "../common/halo_rice.h"
#include "../common/halo_science.h"

static int failures;
static const char *current;

#define FAIL_AT(...)                                    \
    do {                                                \
        printf("FAIL %s (line %d): ", current, __LINE__); \
        printf(__VA_ARGS__);                            \
        printf("\n");                                   \
        failures++;                                     \
        return;                                         \
    } while (0)

#define CHECK(cond)                       \
    do {                                  \
        if (!(cond)) {                    \
            FAIL_AT("%s", #cond);         \
        }                                 \
    } while (0)

#define CHECK_EQ(actual, expect)                                                                   \
    do {                                                                                           \
        long long a_ = (long long)(actual), e_ = (long long)(expect);                              \
        if (a_ != e_) {                                                                            \
            FAIL_AT("%s = %lld (0x%llx), expected %lld (0x%llx)", #actual, a_, (unsigned long long)a_, \
                    e_, (unsigned long long)e_);                                                   \
        }                                                                                          \
    } while (0)

#define CHECK_NEAR(actual, expect, tol)                                             \
    do {                                                                            \
        double a_ = (actual), e_ = (expect);                                        \
        if (!(a_ - e_ <= (tol) && e_ - a_ <= (tol))) {                              \
            FAIL_AT("%s = %.9f, expected %.9f +- %g", #actual, a_, e_, (double)(tol)); \
        }                                                                           \
    } while (0)

/* stdout is a pipe under the test runner and fully buffered: print PASS and flush, so output that
 * precedes a crash (the segfault arm) and the PASS line next to its test survive. */
#define PASS()              \
    do {                    \
        printf("PASS %s\n", current); \
        fflush(stdout);     \
    } while (0)

/* ---- framing --------------------------------------------------------------------------- */

/* Host test binary: keep the parser and the 10 KB buffers off the stack. */
static struct halo_parser parser;
static uint8_t frame[80];
static uint8_t small[8];
static uint8_t big_payload[HALO_MAX_FRAME]; /* an exact longest payload fills its last two bytes too */
static uint8_t coded[40000];
static int16_t block[HALO_BLOCK_SAMPLES];
static int16_t back[HALO_BLOCK_SAMPLES];
/* The Rice coder still takes blocks up to HALO_MAX_SAMPLES, for the cost experiments. */
static int16_t big_block[HALO_MAX_SAMPLES];
static int16_t big_back[HALO_MAX_SAMPLES];

/* Fill the scratch buffers with known values before the first test. */
static void touch_and_init(void)
{
    memset(coded, 0xA5, sizeof(coded));
    memset(block, 0, sizeof(block));
    memset(back, 0, sizeof(back));
    halo_parser_init(&parser);
}

/* Feeds buf to the parser and records every good frame. */
struct found {
    size_t count;
    size_t len;
    uint32_t skips_at[8];
    uint32_t crcs_at[8];
    uint8_t type;
    uint8_t payload[64];
};

static void feed_all(struct found *f, const uint8_t *buf, size_t len)
{
    memset(f, 0, sizeof(*f));
    for (size_t i = 0; i < len; i++) {
        uint8_t type = 0;
        const uint8_t *payload = NULL;
        size_t plen = 0;

        if (halo_parser_feed(&parser, buf[i], &type, &payload, &plen) == 1) {
            if (f->count < 8u) {
                f->skips_at[f->count] = parser.sync_skips;
                f->crcs_at[f->count] = parser.crc_errors;
            }
            f->type = type;
            f->len = plen;
            memcpy(f->payload, payload, plen < sizeof(f->payload) ? plen : sizeof(f->payload));
            f->count++;
        }
    }
}

static void crc_check_value_is_0x29b1(void)
{
    const uint8_t check[] = "123456789";
    uint16_t crc = HALO_CRC_INIT;

    for (size_t i = 0; i < 9u; i++) {
        crc = halo_crc16_update(crc, check[i]);
    }
    CHECK_EQ(crc, 0x29B1);
    CHECK_EQ(halo_crc16(check, 9), 0x29B1);
    CHECK_EQ(halo_crc16(check, 0), 0xFFFF);
    PASS();
}

static size_t build_sync(void)
{
    const struct halo_sync s = {.frame = 7};

    assert(halo_sync_pack(&s, small) == HALO_SYNC_LEN);
    return halo_frame_build(HALO_T_SYNC, small, HALO_SYNC_LEN, frame, sizeof(frame));
}

/* One frame of every type, through the field layout and the builder and back through the parser. */
static void frame_round_trip_for_every_type(void)
{
    const struct halo_hk hk = {.frame = 7, .meteo_seq = 9, .meteo_t_ms = 123456u,
                               .pressure_pa = 6543u, .temp_cdeg = -1245, .meteo_chk = 0xABCD,
                               .tlm_backlog = 3, .cmd_count = 11, .param_crc = 0x1234};
    const struct halo_cmd cmd = {.id = 0x0102, .op = HALO_OP_PARAM_SET, .arg = 0x3F123456u};
    const struct halo_ack ack = {.id = 0x0102, .status = HALO_STATUS_BAD_OP, .param_crc = 0x0304};
    const struct halo_sci_hdr sci = {.block = 0x0102, .n = 1};
    const struct halo_sci_out_hdr sci_out = {.block = 0x0102, .n = 1, .nbits = 1234u};
    const struct halo_log_hdr log = {.part = 0x0102, .last = 1};
    const struct halo_trace_event ev = {.t_us = 99u, .kind = HALO_KIND_SWITCH_IN, .thread = 2,
                                        .arg = 0x0A0B};
    uint8_t payload[32] = {0};
    const uint8_t types[] = {HALO_T_SYNC, HALO_T_HK,    HALO_T_SCI, HALO_T_SCI_OUT, HALO_T_CMD,
                             HALO_T_ACK,  HALO_T_LOG,   HALO_T_TRACE};
    struct halo_hk hk_back;
    struct halo_cmd cmd_back;
    struct halo_ack ack_back;
    struct halo_sci_hdr sci_back;
    struct halo_sci_out_hdr sci_out_back;
    struct halo_log_hdr log_back;
    struct halo_trace_event ev_back;
    struct found f;
    size_t len;

    halo_parser_init(&parser);
    for (size_t i = 0; i < sizeof(types); i++) {
        size_t plen = 1;

        /* Distinct payloads per type keep the eight runs distinguishable. */
        payload[0] = (uint8_t)i;
        switch (types[i]) {
        case HALO_T_SYNC:
            plen = 2;
            payload[0] = (uint8_t)i;
            payload[1] = 0;
            break;
        case HALO_T_HK:
            plen = halo_hk_pack(&hk, payload);
            break;
        case HALO_T_CMD:
            plen = halo_cmd_pack(&cmd, payload);
            break;
        case HALO_T_ACK:
            plen = halo_ack_pack(&ack, payload);
            break;
        case HALO_T_SCI:
            plen = halo_sci_hdr_pack(&sci, payload) + 2u;
            break;
        case HALO_T_SCI_OUT:
            plen = halo_sci_out_hdr_pack(&sci_out, payload) + 1u;
            break;
        case HALO_T_LOG:
            plen = halo_log_hdr_pack(&log, payload) + 2u;
            break;
        default:
            /* TRACE: count 1 then the event. */
            plen = halo_trace_pack(&(struct halo_trace){.count = 1}, payload) +
                   halo_trace_event_pack(&ev, &payload[1]);
            break;
        }
        len = halo_frame_build(types[i], payload, plen, frame, sizeof(frame));
        CHECK_EQ(len, plen + HALO_OVERHEAD);
        CHECK_EQ(frame[0], 0xA5);
        CHECK_EQ(frame[1], types[i]);
        CHECK_EQ(frame[2], (uint8_t)plen);
        CHECK_EQ(frame[3], (uint8_t)(plen >> 8));
        CHECK_EQ(frame[len - 2u], halo_crc16(&frame[1], plen + 3u) >> 8);
        feed_all(&f, frame, len);
        CHECK_EQ(f.count, 1);
        CHECK_EQ(f.type, types[i]);
        CHECK_EQ(f.len, plen);
        CHECK(memcmp(f.payload, payload, plen) == 0);
    }
    /* And the payloads unpack back to the structs. */
    memset(small, 0, sizeof(small));
    CHECK_EQ(halo_hk_unpack(small, HALO_HK_LEN - 1u, &hk_back), -1); /* wrong length first */
    payload[0] = 0;
    CHECK_EQ(halo_hk_pack(&hk, payload), HALO_HK_LEN);
    CHECK_EQ(halo_hk_unpack(payload, HALO_HK_LEN, &hk_back), 0);
    CHECK_EQ(hk_back.frame, 7);
    CHECK_EQ(hk_back.meteo_seq, 9);
    CHECK_EQ(hk_back.meteo_t_ms, 123456u);
    CHECK_EQ(hk_back.pressure_pa, 6543u);
    CHECK_EQ(hk_back.temp_cdeg, -1245);
    CHECK_EQ(hk_back.meteo_chk, 0xABCD);
    CHECK_EQ(hk_back.tlm_backlog, 3);
    CHECK_EQ(hk_back.cmd_count, 11);
    CHECK_EQ(hk_back.param_crc, 0x1234);
    CHECK_EQ(halo_cmd_pack(&cmd, payload), HALO_CMD_LEN);
    CHECK_EQ(payload[2], HALO_OP_PARAM_SET);
    CHECK_EQ(halo_cmd_unpack(payload, HALO_CMD_LEN, &cmd_back), 0);
    CHECK_EQ(cmd_back.arg, 0x3F123456u);
    CHECK_EQ(halo_ack_unpack(small, HALO_ACK_LEN - 1u, &ack_back), -1);
    CHECK_EQ(halo_ack_pack(&ack, payload), HALO_ACK_LEN);
    CHECK_EQ(halo_ack_unpack(payload, HALO_ACK_LEN, &ack_back), 0);
    CHECK_EQ(ack_back.status, HALO_STATUS_BAD_OP);
    CHECK_EQ(halo_sci_hdr_pack(&sci, payload), HALO_SCI_HDR_LEN);
    CHECK_EQ(halo_sci_hdr_unpack(payload, HALO_SCI_HDR_LEN, &sci_back), 0);
    CHECK_EQ(sci_back.n, 1);
    CHECK_EQ(halo_sci_out_hdr_pack(&sci_out, payload), HALO_SCI_OUT_HDR_LEN);
    CHECK_EQ(halo_sci_out_hdr_unpack(payload, HALO_SCI_OUT_HDR_LEN, &sci_out_back), 0);
    CHECK_EQ(sci_out_back.nbits, 1234u);
    payload[0] = 3;
    CHECK_EQ(halo_log_hdr_pack(&log, payload), HALO_LOG_HDR_LEN);
    CHECK_EQ(halo_log_hdr_unpack(payload, HALO_LOG_HDR_LEN, &log_back), 0);
    CHECK_EQ(log_back.last, 1);
    CHECK_EQ(halo_trace_event_pack(&ev, payload), HALO_TRACE_EVENT_LEN);
    CHECK_EQ(halo_trace_event_unpack(payload, HALO_TRACE_EVENT_LEN, &ev_back), 0);
    CHECK_EQ(ev_back.t_us, 99u);
    CHECK_EQ(ev_back.arg, 0x0A0B);
    PASS();
}

static void frame_build_limits(void)
{
    memset(big_payload, 0x5A, HALO_MAX_PAYLOAD);
    CHECK_EQ(halo_frame_build(HALO_T_LOG, small, 2, frame, sizeof(frame)), 8);
    /* b"ab": the CRC-16 over b0 02 00 61 62 is 0xA6A5, so the whole frame is as below. */
    {
        memcpy(small, "ab", 2);
        CHECK_EQ(halo_frame_build(HALO_T_LOG, small, 2, frame, sizeof(frame)), 8);
        CHECK(memcmp(frame, "\xA5\xB0\x02\x00\x61\x62\xA6\xA5", 8) == 0);
        memset(small, 0, sizeof(small));
    }
    /* Too long, and one byte too small a buffer. */
    CHECK_EQ(halo_frame_build(HALO_T_LOG, big_payload, HALO_MAX_PAYLOAD + 1u, frame, sizeof(frame)), 0);
    CHECK_EQ(halo_frame_build(HALO_T_LOG, small, 2, frame, 7), 0);
    CHECK_EQ(halo_frame_build(HALO_T_LOG, small, 2, frame, 8), 8);
    /* The longest payload fills exactly HALO_MAX_FRAME bytes there. */
    CHECK_EQ(halo_frame_build(HALO_T_LOG, big_payload, HALO_MAX_PAYLOAD, big_payload,
                              sizeof(big_payload)),
             HALO_MAX_FRAME);
    PASS();
}

static void parser_skips_garbage(void)
{
    const uint8_t garbage[] = {0x00, 0xA4, 0xFF, 0x13};
    size_t len = build_sync();
    struct found f;

    halo_parser_init(&parser);
    feed_all(&f, garbage, sizeof(garbage));
    CHECK_EQ(f.count, 0);
    CHECK_EQ(parser.sync_skips, 4);
    feed_all(&f, frame, len);
    CHECK_EQ(f.count, 1);
    CHECK_EQ(f.type, HALO_T_SYNC);
    CHECK_EQ(f.len, 2);
    CHECK_EQ(parser.sync_skips, 4);
    PASS();
}

static void parser_finds_the_good_frame_after_a_bad_crc(void)
{
    uint8_t corrupted[24];
    uint8_t payload[4] = {0x11, 0x09, 0x22, 0x33};
    size_t bad = halo_frame_build(HALO_T_LOG, payload, sizeof(payload), corrupted, sizeof(corrupted));
    size_t good = build_sync();
    struct found f;

    corrupted[5] ^= 0x40; /* flip a payload byte */
    halo_parser_init(&parser);
    feed_all(&f, corrupted, bad);
    assert(f.count == 0);
    CHECK_EQ(f.count, 0);
    feed_all(&f, frame, good);
    CHECK_EQ(parser.crc_errors, 1);
    CHECK_EQ(f.count, 1);
    CHECK_EQ(f.type, HALO_T_SYNC);
    CHECK_EQ(f.len, 2);
    CHECK(memcmp(f.payload, "\x07\x00", 2) == 0);
    PASS();
}

/* A length over HALO_MAX_PAYLOAD (0x8100) is a length error as soon as the header is in: the
 * parser drops the 0xA5 and the three bytes after it (sync skips) and takes the SYNC behind it.
 * A sync byte inside a header comes back too: in A5 A5 02 00 the first header (type A5, len 2)
 * fails its CRC after 8 bytes, the second (A5 02 00 A5: len 0xA500) is a length error, and the
 * SYNC frame's own 0xA5 starts the next header. */
static void parser_finds_the_good_frame_after_a_bad_length(void)
{
    uint8_t stream[12];
    const uint8_t bad[] = {0xA5, HALO_T_LOG, 0x00, 0x81};
    const uint8_t trick[] = {0xA5, 0xA5, 0x02, 0x00};
    size_t good = build_sync();
    struct found f;

    memcpy(stream, bad, sizeof(bad));
    memcpy(&stream[sizeof(bad)], frame, good);
    halo_parser_init(&parser);
    feed_all(&f, stream, sizeof(bad) + good);
    CHECK_EQ(f.count, 1);
    CHECK_EQ(f.type, HALO_T_SYNC);
    CHECK_EQ(f.len, HALO_SYNC_LEN);
    CHECK_EQ(parser.len_errors, 1);
    CHECK_EQ(parser.crc_errors, 0);
    CHECK_EQ(parser.sync_skips, 3);

    memcpy(stream, trick, sizeof(trick));
    memcpy(&stream[sizeof(trick)], frame, good);
    halo_parser_init(&parser);
    feed_all(&f, stream, sizeof(trick) + good);
    CHECK_EQ(f.count, 1);
    CHECK_EQ(f.type, HALO_T_SYNC);
    CHECK_EQ(parser.len_errors, 1);
    CHECK_EQ(parser.crc_errors, 1);
    CHECK_EQ(parser.sync_skips, 2);
    PASS();
}

static void parser_takes_two_frames_back_to_back(void)
{
    uint8_t two[40];
    const struct halo_ack ack = {.id = 1, .status = HALO_STATUS_OK, .param_crc = 0x0102};
    const struct halo_sync s = {.frame = 2};
    size_t n = 0;
    struct found f;

    /* The payload goes through small: packing it into two would let the header overwrite it. */
    n += halo_frame_build(HALO_T_SYNC, small, halo_sync_pack(&s, small), &two[n], sizeof(two) - n);
    n += halo_frame_build(HALO_T_ACK, small, halo_ack_pack(&ack, small), &two[n], sizeof(two) - n);
    halo_parser_init(&parser);
    feed_all(&f, two, n);
    CHECK_EQ(f.count, 2);
    CHECK_EQ(f.type, HALO_T_ACK);
    CHECK_EQ(f.len, HALO_ACK_LEN);
    CHECK(memcmp(f.payload, "\x01\x00\x00\x02\x01", HALO_ACK_LEN) == 0);
    CHECK_EQ(parser.crc_errors, 0);
    CHECK_EQ(parser.sync_skips, 0);
    PASS();
}

/* A wrong length that is still <= HALO_MAX_PAYLOAD is no length error: the bad frame (len 20,
 * 2 bytes sent, 7 in all) waits for 26 bytes, which end on the last byte of the ACK behind the
 * SYNC. Only then its CRC fails; the parser rescans after its 0xA5 (6 sync skips) and hands out
 * the SYNC on that byte. The ACK is complete in the buffer too and comes out on the next feed,
 * before that feed's byte is used, so neither good frame is lost. */
static size_t build_into(uint8_t *out, size_t cap, uint8_t type, const uint8_t *payload,
                         size_t len)
{
    return halo_frame_build(type, payload, len, out, cap);
}

static void parser_bad_length_does_not_swallow_frames_behind_it(void)
{
    uint8_t stream[64];
    uint8_t pl[HALO_SYNC_LEN];
    const uint8_t bad[] = {HALO_SYNC, HALO_T_LOG, 0x14, 0x00, 'x', 0x00, 0x00}; /* len 20, 2 sent */
    const struct halo_sync s1 = {.frame = 0x0102};
    const uint8_t ack1[] = {0x34, 0x12, HALO_STATUS_OK, 0x78, 0x56};
    const struct halo_sync s2 = {.frame = 0x0304};
    const uint8_t ack2[] = {0x78, 0x56, HALO_STATUS_BAD_OP, 0x12, 0x34};
    size_t n = 0;
    size_t held;
    struct found f;

    memcpy(&stream[n], bad, sizeof(bad));
    n += sizeof(bad);
    n += build_into(stream + n, sizeof(stream) - n, HALO_T_SYNC, pl, halo_sync_pack(&s1, pl));
    n += build_into(stream + n, sizeof(stream) - n, HALO_T_ACK, ack1, sizeof(ack1));
    held = n; /* 26: the bad frame, the SYNC and the ACK */
    CHECK_EQ(held, 26u);
    n += build_into(stream + n, sizeof(stream) - n, HALO_T_SYNC, pl, halo_sync_pack(&s2, pl));
    n += build_into(stream + n, sizeof(stream) - n, HALO_T_ACK, ack2, sizeof(ack2));

    /* The whole stream: all four good frames come out, the last is the second ACK. */
    halo_parser_init(&parser);
    feed_all(&f, stream, n);
    CHECK_EQ(f.count, 4);
    CHECK_EQ(f.type, HALO_T_ACK);
    CHECK(memcmp(f.payload, "\x78\x56\x01\x12\x34", HALO_ACK_LEN) == 0);
    CHECK_EQ(parser.crc_errors, 1);
    CHECK_EQ(parser.len_errors, 0);
    CHECK_EQ(parser.sync_skips, 6);

    /* The stream stops after the first ACK: the SYNC comes out, the ACK waits for one more byte. */
    halo_parser_init(&parser);
    feed_all(&f, stream, held);
    CHECK_EQ(f.count, 1);
    CHECK_EQ(f.type, HALO_T_SYNC);
    CHECK(memcmp(f.payload, "\x02\x01", 2) == 0);
    {
        uint8_t type = 0;
        const uint8_t *payload = NULL;
        size_t plen = 0;

        CHECK_EQ(halo_parser_feed(&parser, 0xEE, &type, &payload, &plen), 1);
        CHECK_EQ(type, HALO_T_ACK);
        CHECK_EQ(plen, HALO_ACK_LEN);
        CHECK(memcmp(payload, "\x34\x12\x00\x78\x56", HALO_ACK_LEN) == 0);
        /* The 0xEE behind the ACK and this one are line noise. */
        CHECK_EQ(halo_parser_feed(&parser, 0xEE, &type, &payload, &plen), 0);
        CHECK_EQ(parser.sync_skips, 8);
    }
    PASS();
}

static void parser_accepts_a_long_frame_byte_by_byte(void)
{
    size_t len;
    struct found f;

    memset(big_payload, 0x33, HALO_MAX_PAYLOAD);
    len = halo_frame_build(HALO_T_LOG, big_payload, HALO_MAX_PAYLOAD, frame, sizeof(frame));
    halo_parser_init(&parser);
    for (size_t i = 0; i < len; i++) {
        uint8_t type = 0;
        const uint8_t *payload = NULL;
        size_t plen = 0;
        int got = halo_parser_feed(&parser, frame[i], &type, &payload, &plen);

        CHECK(got == (i + 1u == len ? 1 : 0));
        if (got == 1) {
            CHECK_EQ(type, HALO_T_LOG);
            CHECK_EQ(plen, HALO_MAX_PAYLOAD);
            CHECK(payload[0] == 0x33 && payload[HALO_MAX_PAYLOAD - 1u] == 0x33);
        }
    }
    (void)f;
    PASS();
}

/* ---- messages -------------------------------------------------------------------------- */

static void every_unpack_rejects_a_wrong_length(void)
{
    struct halo_sync s;
    struct halo_hk hk;
    struct halo_cmd cmd;
    struct halo_ack ack;
    struct halo_sci_hdr sci;
    struct halo_sci_out_hdr sci_out;
    struct halo_log_hdr log;
    struct halo_trace tr;
    struct halo_trace_event ev;
    uint8_t buf[HALO_TRACE_MAX_LEN];

    memset(buf, 0, sizeof(buf));
    CHECK_EQ(halo_sync_unpack(buf, HALO_SYNC_LEN - 1u, &s), -1);
    CHECK_EQ(halo_sync_unpack(buf, HALO_SYNC_LEN + 1u, &s), -1);
    CHECK_EQ(halo_hk_unpack(buf, HALO_HK_LEN - 1u, &hk), -1);
    CHECK_EQ(halo_hk_unpack(buf, HALO_HK_LEN + 1u, &hk), -1);
    CHECK_EQ(halo_cmd_unpack(buf, HALO_CMD_LEN - 1u, &cmd), -1);
    CHECK_EQ(halo_cmd_unpack(buf, HALO_CMD_LEN + 1u, &cmd), -1);
    CHECK_EQ(halo_ack_unpack(buf, HALO_ACK_LEN - 1u, &ack), -1);
    CHECK_EQ(halo_ack_unpack(buf, HALO_ACK_LEN + 1u, &ack), -1);
    CHECK_EQ(halo_sci_hdr_unpack(buf, HALO_SCI_HDR_LEN - 1u, &sci), -1);
    CHECK_EQ(halo_sci_hdr_unpack(buf, HALO_SCI_HDR_LEN + 1u, &sci), -1);
    CHECK_EQ(halo_sci_out_hdr_unpack(buf, HALO_SCI_OUT_HDR_LEN - 1u, &sci_out), -1);
    CHECK_EQ(halo_sci_out_hdr_unpack(buf, HALO_SCI_OUT_HDR_LEN + 1u, &sci_out), -1);
    CHECK_EQ(halo_log_hdr_unpack(buf, HALO_LOG_HDR_LEN - 1u, &log), -1);
    CHECK_EQ(halo_log_hdr_unpack(buf, HALO_LOG_HDR_LEN + 1u, &log), -1);
    CHECK_EQ(halo_trace_event_unpack(buf, HALO_TRACE_EVENT_LEN - 1u, &ev), -1);
    CHECK_EQ(halo_trace_event_unpack(buf, HALO_TRACE_EVENT_LEN + 1u, &ev), -1);
    CHECK_EQ(halo_trace_unpack(buf, 0, &tr), -1);
    CHECK_EQ(halo_trace_unpack(buf, 1 + HALO_TRACE_EVENT_LEN, &tr), -1); /* count says 0 */
    buf[0] = 2;
    CHECK_EQ(halo_trace_unpack(buf, 1 + HALO_TRACE_EVENT_LEN, &tr), -1);
    buf[0] = HALO_TRACE_MAX;
    CHECK_EQ(halo_trace_unpack(buf, HALO_TRACE_MAX_LEN, &tr), 0);
    buf[0] = HALO_TRACE_MAX + 1u;
    CHECK_EQ(halo_trace_unpack(buf, HALO_TRACE_MAX_LEN, &tr), -1);
    PASS();
}

static void meteo_chk_changes_with_every_field(void)
{
    const uint16_t base = halo_meteo_chk(5, 1000u, 5475u, -5600);

    CHECK_EQ(base, halo_meteo_chk(5, 1000u, 5475u, -5600));
    CHECK(halo_meteo_chk(6, 1000u, 5475u, -5600) != base);
    CHECK(halo_meteo_chk(5, 1001u, 5475u, -5600) != base);
    CHECK(halo_meteo_chk(5, 1000u, 5476u, -5600) != base);
    CHECK(halo_meteo_chk(5, 1000u, 5475u, -5599) != base);
    /* The four covered fields sit consecutively, little-endian, before cmd_count and param_crc. */
    {
        struct halo_hk hk = {.meteo_seq = 5, .meteo_t_ms = 1000u, .pressure_pa = 5475u,
                             .temp_cdeg = -5600};
        uint8_t buf[HALO_HK_LEN];

        halo_hk_pack(&hk, buf);
        CHECK_EQ(halo_crc16(&buf[2], 12), base);
    }
    PASS();
}

/* ---- science --------------------------------------------------------------------------- */

/*
 * Block 0, x[0]: state starts at 0x9E3779B9, and tri(0) = 0 - 0x8000 = -32768, so
 * x[0] = (-32768 >> 3) + (-32768 >> 4) + noise = -4096 - 2048 + noise.
 * The first xorshift step gives state = 0x510C4619, so noise = (0x510C4619 >> 27) - 16 = 10 - 16
 * = -6 and x[0] = -6150.
 * j = 1: p1 = 40, p2 = 90, so tri(40) = 80 - 32768 = -32688 and tri(90) = 180 - 32768 = -32588.
 * -32688 >> 3 = -4086 and -32588 >> 4 = floor(-2036.75) = -2037.  The next state is
 * 0xE02E553E with noise 28 - 16 = 12 and x[1] = -4086 - 2037 + 12 = -6111.
 * j = 2: p1 = 80 gives tri 160 - 32768 = -32608, >> 3 = -4076; p2 = 180 gives tri
 * 360 - 32768 = -32408, >> 4 = -2025.5 floored = -2026, and the state 0x7BB98F3A has
 * noise 15 - 16 = -1, so x[2] = -4076 - 2026 - 1 = -6103.
 */
static void science_block_zero_matches_the_formula(void)
{
    int16_t x[HALO_BLOCK_SAMPLES];
    int16_t lo = INT16_MAX;
    int16_t hi = INT16_MIN;

    CHECK_EQ(halo_tri(0), -32768);
    CHECK_EQ(halo_tri(40), -32688);
    CHECK_EQ(halo_tri(90), -32588);
    CHECK_EQ(halo_tri(0x7FFF), 32766);  /* 2 * 0x7FFF - 0x8000 */
    CHECK_EQ(halo_tri(0x8000), 32766);  /* 0x17FFE - 2 * 0x8000 */
    CHECK_EQ(halo_tri(0xFFFF), -32768); /* 0x17FFE - 2 * 0xFFFF */
    CHECK_EQ(halo_tri(0x18000), 32766); /* 0x18000 & 0xFFFF is 0x8000 */
    halo_science_block(0, x);
    CHECK_EQ(x[0], -4096 - 2048 - 6);
    CHECK_EQ(x[1], -4086 - 2037 + 12);
    CHECK_EQ(x[2], -4076 - 2026 - 1); /* -6103 */
    for (size_t j = 0; j < HALO_BLOCK_SAMPLES; j++) {
        lo = (x[j] < lo) ? x[j] : lo;
        hi = (x[j] > hi) ? x[j] : hi;
    }
    /* Two waves of at most 4096 and 2048 plus noise stay well inside int16. */
    CHECK(lo >= -23000 && hi <= 23000);
    PASS();
}

/* ---- Rice codec ------------------------------------------------------------------------ */

static void rice_round_trip_blocks_0_to_9(void)
{
    for (uint16_t b = 0; b < 10u; b++) {
        uint32_t nbits = 0;
        size_t n = halo_rice_encode((halo_science_block(b, block), block), HALO_BLOCK_SAMPLES, coded,
                                    sizeof(coded), &nbits);

        CHECK(n > 0u);
        CHECK_EQ(n, (nbits + 7u) / 8u);
        CHECK_EQ(halo_rice_decode(coded, n, nbits, HALO_BLOCK_SAMPLES, back), 0);
        for (size_t j = 0; j < HALO_BLOCK_SAMPLES; j++) {
            CHECK_EQ(back[j], block[j]);
        }
    }
    PASS();
}

/* Block 10 at n=512 (hc-01f): a wrong count in the SCI_OUT header breaks the decode, a right
 * one decodes to the same 512 samples the generator gives. */
static void rice_block_10_round_trip_at_n512(void)
{
    uint32_t nbits = 0;
    size_t n;

    CHECK_EQ((unsigned)HALO_BLOCK_SAMPLES, 512u);
    halo_science_block(10u, block);
    n = halo_rice_encode(block, HALO_BLOCK_SAMPLES, coded, sizeof(coded), &nbits);
    CHECK(n > 0u);
    CHECK_EQ(n, (nbits + 7u) / 8u);
    CHECK_EQ(halo_rice_decode(coded, n, nbits, HALO_BLOCK_SAMPLES, back), 0);
    for (size_t j = 0; j < HALO_BLOCK_SAMPLES; j++) {
        CHECK_EQ(back[j], block[j]);
    }
    /* One bit more in the header than the stream holds makes the decoder read past the stream:
 * a value with the one extra bit left over, or a short read when that last bit cannot finish. */
    {
        int rc = halo_rice_decode(coded, ((nbits + 1u) + 7u) / 8u, nbits + 1u, HALO_BLOCK_SAMPLES,
                                  back);

        CHECK(rc == HALO_RICE_ERR_LEFT || rc == HALO_RICE_ERR_SHORT);
    }
    PASS();
}

static void rice_round_trip_edge_inputs(void)
{
    static const int16_t edges[] = {0, INT16_MIN, INT16_MAX, -1, 1};

    for (size_t mode = 0; mode < 5u; mode++) {
        for (size_t j = 0; j < HALO_BLOCK_SAMPLES; j++) {
            block[j] = edges[(j + mode) % 5u];
        }
        uint32_t nbits = 0;
        size_t n = halo_rice_encode(block, HALO_BLOCK_SAMPLES, coded, sizeof(coded), &nbits);
        CHECK(n > 0u);
        CHECK_EQ(halo_rice_decode(coded, n, nbits, HALO_BLOCK_SAMPLES, back), 0);
        for (size_t j = 0; j < HALO_BLOCK_SAMPLES; j++) {
            CHECK_EQ(back[j], block[j]);
        }
    }
    /* A single +65535 step is the worst case and needs the 17-bit escape. */
    for (size_t j = 0; j < HALO_BLOCK_SAMPLES; j++) {
        block[j] = (j == 0u) ? INT16_MIN : INT16_MAX;
    }
    {
        uint32_t nbits = 0;
        size_t n = halo_rice_encode(block, HALO_BLOCK_SAMPLES, coded, sizeof(coded), &nbits);
        CHECK(n > 0u);
        CHECK_EQ(halo_rice_decode(coded, n, nbits, HALO_BLOCK_SAMPLES, back), 0);
        CHECK_EQ(back[0], INT16_MIN);
        for (size_t j = 1; j < HALO_BLOCK_SAMPLES; j++) {
            CHECK_EQ(back[j], INT16_MAX);
        }
    }
    PASS();
}

/* The escape is 24 ones and u in 17 bits (41 bits). */
static void rice_escape_and_k_choice(void)
{
    uint32_t nbits = 0;

    /* All zero: every difference is 0, the cheapest k is 0 (one zero bit per sample). */
    memset(block, 0, sizeof(block));
    CHECK_EQ(halo_rice_encode(block, HALO_GROUP, coded, sizeof(coded), &nbits), 9u);
    CHECK_EQ(nbits, HALO_K_BITS + HALO_GROUP); /* 4-bit k = 0, then 64 zero bits */
    CHECK_EQ(coded[0], 0x00); /* MSB first: the k nibble 0, then zero bits */
    /* One step: 64 samples of -32768. The first difference is -32768 (u = 65535, an escape at
     * every k below 12), the other 63 are 0. k = 0 costs 4 + 41 + 63 = 108 bits: 14 bytes, the
     * last with 4 pad bits. */
    for (size_t j = 0; j < HALO_GROUP; j++) {
        block[j] = INT16_MIN;
    }
    CHECK_EQ(halo_rice_encode(block, HALO_GROUP, coded, sizeof(coded), &nbits), 14u);
    CHECK_EQ(nbits, 108u);
    CHECK_EQ(coded[0], 0x0F); /* the k nibble 0, then the first 4 of the 24 ones */
    CHECK_EQ(halo_rice_decode(coded, 14u, nbits, HALO_GROUP, back), 0);
    for (size_t j = 0; j < HALO_GROUP; j++) {
        CHECK_EQ(back[j], INT16_MIN);
    }
    /* The largest step: -32768, then 63 samples of +32767. The differences are -32768 (u = 65535)
     * and +65535 (u = 131070, the top escape value), then 62 zeros: 4 + 41 + 41 + 62 = 148 bits,
     * 19 bytes. */
    for (size_t j = 1; j < HALO_GROUP; j++) {
        block[j] = INT16_MAX;
    }
    CHECK_EQ(halo_rice_encode(block, HALO_GROUP, coded, sizeof(coded), &nbits), 19u);
    CHECK_EQ(nbits, 148u);
    CHECK_EQ(coded[0], 0x0F);
    CHECK_EQ(halo_rice_decode(coded, 19u, nbits, HALO_GROUP, back), 0);
    CHECK_EQ(back[0], INT16_MIN);
    CHECK_EQ(back[1], INT16_MAX);
    CHECK_EQ(back[HALO_GROUP - 1u], INT16_MAX);
    /* A tie goes to the smaller k: 1, 0, 1, 0, ... gives u = 2, 1, 2, 1, ..., which costs 3 and 2
     * bits at both k = 0 and k = 1 (160 bits each), and more from k = 2 on. */
    for (size_t j = 0; j < HALO_GROUP; j++) {
        block[j] = (int16_t)((j % 2u == 0u) ? 1 : 0);
    }
    CHECK_EQ(halo_rice_encode(block, HALO_GROUP, coded, sizeof(coded), &nbits), 21u);
    CHECK_EQ(nbits, HALO_K_BITS + 160u);
    CHECK_EQ(coded[0] >> 4, 0);
    PASS();
}

/* The bus controller decodes into 512 samples. A participant's frame that says n = 2048 with
 * 2048 good samples behind it must be refused before the first one is written. */
static void rice_decode_block_refuses_another_n(void)
{
    static int16_t guarded[HALO_GROUP * 3u];
    uint32_t nbits = 0;
    size_t n;

    for (size_t i = 0; i < 2u * HALO_GROUP; i++) {
        block[i] = (int16_t)i;
    }
    n = halo_rice_encode(block, 2u * HALO_GROUP, coded, sizeof(coded), &nbits);
    CHECK(n > 0u);
    for (size_t i = 0; i < 3u * HALO_GROUP; i++) {
        guarded[i] = 0x5A5A;
    }
    CHECK_EQ(halo_rice_decode_block(coded, n, nbits, 2u * HALO_GROUP, guarded, HALO_GROUP),
             HALO_RICE_ERR_ARG);
    for (size_t i = 0; i < 3u * HALO_GROUP; i++) {
        CHECK_EQ(guarded[i], 0x5A5A);
    }
    CHECK_EQ(halo_rice_decode_block(coded, n, nbits, 2u * HALO_GROUP, guarded, 2u * HALO_GROUP), 0);
    CHECK_EQ(guarded[2u * HALO_GROUP - 1u], 127);
    CHECK_EQ(guarded[2u * HALO_GROUP], 0x5A5A);
}

static void rice_decode_errors(void)
{
    uint32_t nbits = 0;
    size_t n;

    /* All zero: 4-bit k = 0 and 64 zero bits, so 68 bits in 9 bytes. */
    memset(block, 0, sizeof(block));
    n = halo_rice_encode(block, HALO_GROUP, coded, sizeof(coded), &nbits);
    CHECK_EQ(n, 9u);
    CHECK_EQ(nbits, 68u);
    CHECK_EQ(halo_rice_decode(coded, n + 1u, nbits, HALO_GROUP, back), HALO_RICE_ERR_LEN);
    /* One byte short: one less than ceil(nbits / 8). */
    CHECK_EQ(halo_rice_decode(coded, n - 1u, nbits, HALO_GROUP, back), HALO_RICE_ERR_LEN);
    /* A bad n is ERR_ARG even when the length is bogus too. */
    CHECK_EQ(halo_rice_decode(coded, 0, nbits, HALO_GROUP + 1u, back), HALO_RICE_ERR_ARG);
    CHECK_EQ(halo_rice_decode(coded, 0, nbits, 0, back), HALO_RICE_ERR_ARG);
    CHECK_EQ(halo_rice_decode(coded, 0, nbits, HALO_MAX_SAMPLES + 1u, back), HALO_RICE_ERR_ARG);
    CHECK_EQ(halo_rice_decode(coded, 0, nbits, HALO_MAX_SAMPLES + HALO_GROUP, back),
             HALO_RICE_ERR_ARG);
    /* One bit short: nbits - 1 still fits the 9 bytes, but the last zero bit is gone. */
    CHECK_EQ(halo_rice_decode(coded, 9u, nbits - 1u, HALO_GROUP, back), HALO_RICE_ERR_SHORT);
    /* One zero byte carries 8 more bits than were written. */
    memset(block, 0, sizeof(block));
    n = halo_rice_encode(block, HALO_GROUP, coded, sizeof(coded), &nbits);
    coded[n] = 0x00;
    CHECK_EQ(halo_rice_decode(coded, n + 1u, nbits + 8u, HALO_GROUP, back), HALO_RICE_ERR_LEFT);
    /* Padding: the all-zero group's 68 bits leave the low 4 bits of byte 8 as pad. Bit 68 (0x08)
     * is the first pad bit; bit 67 (0x10) would be the last sample's stop bit. */
    memset(block, 0, sizeof(block));
    n = halo_rice_encode(block, HALO_GROUP, coded, sizeof(coded), &nbits);
    coded[8] |= 0x08;
    CHECK_EQ(halo_rice_decode(coded, n, nbits, HALO_GROUP, back), HALO_RICE_ERR_PAD);
    coded[8] = 0x01;
    CHECK_EQ(halo_rice_decode(coded, n, nbits, HALO_GROUP, back), HALO_RICE_ERR_PAD);
    /* Hand-built range errors (k = 0, so a short sample is q ones and a zero, no low bits):
     * 0000 | 24 ones | 65534 in 17 bits (x0 = +32767) | 110 (u = 2, +1): x1 = 32768, 48 bits.
     * 0000 | 24 ones | 65535 in 17 bits (x0 = -32768) | 10 (u = 1, -1): x1 = -32769, 47 bits.
     * The decoder stops at x1, before it misses the other 62 samples. */
    {
        static const uint8_t over[6] = {0x0F, 0xFF, 0xFF, 0xF7, 0xFF, 0xF6};
        static const uint8_t under[6] = {0x0F, 0xFF, 0xFF, 0xF7, 0xFF, 0xFC};

        CHECK_EQ(halo_rice_decode(over, sizeof(over), 48u, HALO_GROUP, back), HALO_RICE_ERR_RANGE);
        CHECK_EQ(halo_rice_decode(under, sizeof(under), 47u, HALO_GROUP, back),
                 HALO_RICE_ERR_RANGE);
    }
    PASS();
}

static void rice_encode_wants_a_whole_group_and_the_cap(void)
{
    uint32_t nbits = 0;
    uint8_t small_cap[8];

    memset(big_block, 0, sizeof(big_block));
    CHECK_EQ(halo_rice_encode(big_block, 0, coded, sizeof(coded), &nbits), 0u);
    CHECK_EQ(halo_rice_encode(big_block, HALO_GROUP - 1u, coded, sizeof(coded), &nbits), 0u);
    CHECK_EQ(halo_rice_encode(big_block, HALO_MAX_SAMPLES + 1u, coded, sizeof(coded), &nbits), 0u);
    CHECK_EQ(halo_rice_encode(big_block, 2u * HALO_MAX_SAMPLES, coded, sizeof(coded), &nbits), 0u);
    /* 68 bits of all-zero input need 9 bytes: 8 are one short. */
    CHECK_EQ(halo_rice_encode(big_block, HALO_GROUP, small_cap, sizeof(small_cap), &nbits), 0u);
    CHECK_EQ(halo_rice_encode(big_block, HALO_GROUP, coded, 9u, &nbits), 9u);
    CHECK_EQ(nbits, HALO_K_BITS + HALO_GROUP);
    /* The largest block still encodes into its full size (2048 samples are still allowed). */
    CHECK_EQ(halo_rice_encode(big_block, HALO_MAX_SAMPLES, coded, sizeof(coded), &nbits),
             (size_t)(HALO_MAX_SAMPLES / HALO_GROUP * (HALO_K_BITS + HALO_GROUP) + 7u) / 8u);
    CHECK_EQ(halo_rice_decode(coded, (nbits + 7u) / 8u, nbits, HALO_MAX_SAMPLES, big_back), 0);
    for (size_t j = 0; j < HALO_MAX_SAMPLES; j++) {
        CHECK_EQ(big_back[j], 0);
    }
    PASS();
}

/* ---- atmosphere ------------------------------------------------------------------------ */

static void atmo_values_at_zero(void)
{
    CHECK_NEAR(halo_altitude_m(0.0), 21000.0, 0.0);
    CHECK_NEAR(halo_altitude_m(10.0), 21060.0, 0.0);
    CHECK_NEAR(halo_temp_k(0.0), 217.65, 1e-12);
    CHECK_NEAR(halo_temp_k(10.0), 217.71, 1e-12); /* 216.65 + 0.001 * 60 */
    CHECK_NEAR(halo_pressure_pa(0.0) / 5474.889, 0.8544257875495844, 1e-15);
    CHECK_NEAR(halo_pressure_pa(0.0), 4677.886345571557, 1e-9);
    CHECK_EQ(halo_pressure_view(0.0), 4678u);  /* rounded up from 4677.886 */
    CHECK_EQ(halo_temp_cdeg_view(0.0), -5550); /* rounded down from -5549.999999999997 */
    CHECK_EQ(halo_temp_cdeg_view(1.0), -5549); /* T(1) = 217.656 K, -5549.4 rounds to -5549 */
    CHECK(halo_pressure_pa(5.0) < halo_pressure_pa(0.0)); /* pressure falls as T falls */
    PASS();
}

static void atmo_check_bits(void)
{
    const uint32_t t_ms = 2000u; /* t = 2 s: h = 21012 m, T = 217.662 K, p = 4668.8 Pa */
    const uint32_t p = halo_pressure_view(2.0);
    const int16_t t = halo_temp_cdeg_view(2.0);

    CHECK_EQ(halo_atmo_check(t_ms, p, t), 0);
    CHECK_EQ(halo_atmo_check(t_ms, p + p / 250u, t), 0); /* +0.4 % passes */
    CHECK_EQ(halo_atmo_check(t_ms, p - p / 250u, t), 0);
    CHECK_EQ(halo_atmo_check(t_ms, p + p / 100u, t), HALO_ATMO_CHECK_PRESSURE); /* +1 %, at p = 4669 */
    CHECK_EQ(halo_atmo_check(t_ms, p - p / 100u, t), HALO_ATMO_CHECK_PRESSURE); /* -1 % */
    CHECK_EQ(halo_atmo_check(t_ms, p, t + 25), HALO_ATMO_CHECK_TEMP);
    CHECK_EQ(halo_atmo_check(t_ms, p, t - 25), HALO_ATMO_CHECK_TEMP);
    CHECK_EQ(halo_atmo_check(t_ms, p + p / 100u, t + 25),
             HALO_ATMO_CHECK_PRESSURE | HALO_ATMO_CHECK_TEMP);
    /* The model is evaluated at meteo_t_ms, not at now: t = 0 values pass for t_ms = 0. */
    CHECK_EQ(halo_atmo_check(0u, 4678u, -5550), 0);
    CHECK_EQ(halo_atmo_check(0u, 4678u, -5550 + 25), HALO_ATMO_CHECK_TEMP);
    PASS();
}

/* ---- parameters ------------------------------------------------------------------------ */

static void params_init_set_and_crc(void)
{
    static uint32_t table[HALO_PARAMS_COUNT];
    static uint32_t cal[HALO_PARAMS_COUNT];
    static uint8_t bytes[2u * HALO_PARAMS_COUNT * 4u];
    const uint16_t before = 0xFFFF; /* the zero tables' crc is 0x1634, not this value */

    halo_params_init(table);
    halo_cal_init(cal);
    for (uint32_t i = 0; i < HALO_PARAMS_COUNT; i++) {
        CHECK_EQ(table[i], 0u); /* all zero at boot */
        CHECK_EQ(cal[i], 0u);   /* calibration table all zero before the first CAL */
    }
    memcpy(bytes, table, sizeof(table));
    memcpy(bytes + sizeof(table), cal, sizeof(cal));
    CHECK_EQ(halo_params_crc(table, cal), halo_crc16(bytes, sizeof(bytes)));
    CHECK_EQ(halo_params_crc(table, cal), 0x1634);
    CHECK_EQ(halo_params_set(table, 0x00000001u), 0);
    CHECK_EQ(table[0], 1u);
    CHECK_EQ(halo_params_set(table, 0x3F123456u), 0);
    CHECK_EQ(table[63], 0x123456u);
    CHECK_EQ(halo_params_set(table, 0x40000000u), HALO_PARAMS_SET_BAD_ARG);
    CHECK_EQ(halo_params_set(table, 0xFFFFFFFFu), HALO_PARAMS_SET_BAD_ARG);
    CHECK_EQ(table[63], 0x123456u); /* the bad set leaves the table alone */
    const uint16_t after = halo_params_crc(table, cal);

    CHECK(after != before);
    /* The CRC walks the entries little-endian: entry 0 contributes 01 00 00 00. */
    memcpy(bytes, table, sizeof(table));
    memcpy(bytes + sizeof(table), cal, sizeof(cal));
    CHECK_EQ(halo_params_crc(table, cal), halo_crc16(bytes, sizeof(bytes)));
    table[0] = 2;
    CHECK(halo_params_crc(table, cal) != after);
    PASS();
}

static void cal_table_and_crc_match_hand_values(void)
{
    static uint32_t table[HALO_PARAMS_COUNT];
    static uint32_t cal[HALO_PARAMS_COUNT];
    static uint8_t bytes[2u * HALO_PARAMS_COUNT * 4u];

    halo_params_init(table);
    halo_cal_init(cal);
    CHECK_EQ(halo_params_crc(table, cal), 0x1634); /* CRC-16 of 512 zero bytes */
    halo_cal_table(-212, cal);
    CHECK_EQ(cal[0], 5263); /* round(5474.889) - 212 */
    CHECK_EQ(cal[1], 5051); /* round(5263.376) - 212 */
    CHECK_EQ(cal[2], 4848);
    CHECK_EQ(cal[16], 2718);
    CHECK_EQ(cal[63], 286);
    CHECK_EQ(halo_params_crc(table, cal), 0x0CF9);
    table[0] = 1u;
    table[63] = 0x123456u;
    CHECK_EQ(halo_params_crc(table, cal), 0x1C62);
    halo_cal_table(7, cal);
    CHECK_EQ(cal[0], 5482);
    CHECK_EQ(cal[63], 505);
    memcpy(bytes, table, sizeof(table));
    memcpy(bytes + sizeof(table), cal, sizeof(cal));
    CHECK_EQ(halo_params_crc(table, cal), halo_crc16(bytes, sizeof(bytes)));
    PASS();
}

struct test {
    const char *name;
    void (*fn)(void);
};

static const struct test TESTS[] = {
    {"crc_check_value_is_0x29b1", crc_check_value_is_0x29b1},
    {"frame_round_trip_for_every_type", frame_round_trip_for_every_type},
    {"frame_build_limits", frame_build_limits},
    {"parser_skips_garbage", parser_skips_garbage},
    {"parser_finds_the_good_frame_after_a_bad_crc", parser_finds_the_good_frame_after_a_bad_crc},
    {"parser_finds_the_good_frame_after_a_bad_length", parser_finds_the_good_frame_after_a_bad_length},
    {"parser_takes_two_frames_back_to_back", parser_takes_two_frames_back_to_back},
    {"parser_bad_length_does_not_swallow_frames_behind_it",
     parser_bad_length_does_not_swallow_frames_behind_it},
    {"parser_accepts_a_long_frame_byte_by_byte", parser_accepts_a_long_frame_byte_by_byte},
    {"every_unpack_rejects_a_wrong_length", every_unpack_rejects_a_wrong_length},
    {"meteo_chk_changes_with_every_field", meteo_chk_changes_with_every_field},
    {"science_block_zero_matches_the_formula", science_block_zero_matches_the_formula},
    {"rice_round_trip_blocks_0_to_9", rice_round_trip_blocks_0_to_9},
    {"rice_block_10_round_trip_at_n512", rice_block_10_round_trip_at_n512},
    {"rice_round_trip_edge_inputs", rice_round_trip_edge_inputs},
    {"rice_escape_and_k_choice", rice_escape_and_k_choice},
    {"rice_decode_errors", rice_decode_errors},
    {"rice_decode_block_refuses_another_n", rice_decode_block_refuses_another_n},
    {"rice_encode_wants_a_whole_group_and_the_cap", rice_encode_wants_a_whole_group_and_the_cap},
    {"atmo_values_at_zero", atmo_values_at_zero},
    {"atmo_check_bits", atmo_check_bits},
    {"params_init_set_and_crc", params_init_set_and_crc},
    {"cal_table_and_crc_match_hand_values", cal_table_and_crc_match_hand_values},
};

int main(int argc, char **argv)
{
    const char *filter = argc > 1 ? argv[1] : NULL;
    int ran = 0;

    touch_and_init();
    for (size_t i = 0; i < sizeof(TESTS) / sizeof(TESTS[0]); i++) {
        if (filter != NULL && strstr(TESTS[i].name, filter) == NULL) {
            continue;
        }
        current = TESTS[i].name;
        printf("RUN %s\n", current);
        fflush(stdout);
        TESTS[i].fn();
        ran++;
    }
    printf("%d tests, %d failed\n", ran, failures);
    return failures == 0 ? 0 : 1;
}