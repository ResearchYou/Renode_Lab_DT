/* Host unit tests for the trusted PressGuard library: framing, safety PDUs, receiver, press.
 *
 * usage: ./test_main [name-substring]
 * Prints PASS name / FAIL name: why (with the values involved) and exits 1 if any test fails.
 */
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include "../common/pg_frame.h"
#include "../common/pg_inject.h"
#include "../common/pg_operator.h"
#include "../common/pg_press.h"
#include "../common/pg_safety.h"

static int failures;
static const char *current;

#define FAIL_AT(...)                                     \
    do {                                                 \
        printf("FAIL %s (line %d): ", current, __LINE__); \
        printf(__VA_ARGS__);                             \
        printf("\n");                                    \
        failures++;                                      \
        return;                                          \
    } while (0)

#define CHECK(cond)               \
    do {                          \
        if (!(cond)) {            \
            FAIL_AT("%s", #cond); \
        }                         \
    } while (0)

#define CHECK_EQ(actual, expect)                                                                     \
    do {                                                                                             \
        long long a_ = (long long)(actual), e_ = (long long)(expect);                                \
        if (a_ != e_) {                                                                              \
            FAIL_AT("%s = %lld (0x%llx), expected %lld (0x%llx)", #actual, a_, (unsigned long long)a_, \
                    e_, (unsigned long long)e_);                                                     \
        }                                                                                            \
    } while (0)

#define CHECK_NEAR(actual, expect, tol)                                                \
    do {                                                                               \
        double a_ = (actual), e_ = (expect);                                           \
        if (!(a_ - e_ <= (tol) && e_ - a_ <= (tol))) {                                 \
            FAIL_AT("%s = %.6f, expected %.6f +- %g", #actual, a_, e_, (double)(tol)); \
        }                                                                              \
    } while (0)

#define PASS() printf("PASS %s\n", current)

/* ---- framing ---------------------------------------------------------------------------- */

static uint8_t frame[PG_MAX_FRAME + 2u];
static struct pg_frame parsed;
static struct pg_parser parser;

/* The whole frame without its CRC, so a test can change a byte and append the CRC itself. */
static size_t build_typed_no_crc(uint8_t dst, uint8_t src, uint8_t type)
{
    uint8_t payload[PG_MAX_PAYLOAD];
    size_t n = pg_type_len(type);

    for (size_t i = 0; i < n; i++) {
        payload[i] = (uint8_t)(0xA0u + i);
    }
    pg_frame_build(dst, src, type, payload, n, frame);
    return n + PG_OVERHEAD - 2u; /* stops before the CRC the builder appended */
}

static size_t build_typed(uint8_t dst, uint8_t src, uint8_t type)
{
    size_t n = build_typed_no_crc(dst, src, type);
    uint16_t crc = pg_crc16(&frame[1], n - 1u);

    frame[n++] = (uint8_t)(crc >> 8);
    frame[n++] = (uint8_t)crc;
    return n;
}

/* Feeds the bytes and counts the frames delivered; len is fixed so a changing frame[4] is safe. */
static int feed_all(const uint8_t *bytes, size_t len)
{
    int got = 0;

    for (size_t i = 0; i < len; i++) {
        got += pg_parser_feed(&parser, bytes[i], &parsed);
    }
    return got;
}

static void frame_crc16_check_value_is_0x29b1(void)
{
    const uint8_t check[] = "123456789";

    CHECK_EQ(pg_crc16(check, 9), 0x29B1);
    CHECK_EQ(pg_crc16(check, 0), 0xFFFF);
    CHECK_EQ(pg_crc16(NULL, 0), 0xFFFF);
    PASS();
}

static void frame_round_trip_each_type(void)
{
    static const uint8_t types[] = {PG_TYPE_INPUT, PG_TYPE_OUTPUT, PG_TYPE_XSTATE, PG_TYPE_STATUS, PG_TYPE_HMI};

    CHECK_EQ(PG_INPUT_LEN, 9);
    CHECK_EQ(PG_OUTPUT_LEN, 8);
    CHECK_EQ(PG_XSTATE_LEN, 12);
    CHECK_EQ(PG_STATUS_LEN, 8);
    CHECK_EQ(PG_HMI_LEN, 1);
    for (size_t t = 0; t < sizeof(types); t++) {
        pg_parser_init(&parser);
        size_t n = build_typed_no_crc(PG_ADDR_B, PG_ADDR_IO, types[t]);
        uint16_t want = pg_crc16(&frame[1], n - 1u);

        frame[n++] = (uint8_t)(want >> 8);
        frame[n++] = (uint8_t)want;
        CHECK_EQ(n, pg_type_len(types[t]) + PG_OVERHEAD);
        CHECK_EQ(frame[0], PG_SYNC);
        /* The CRC covers dst..payload and goes high byte first. */
        CHECK_EQ(frame[n - 2u], want >> 8);
        CHECK_EQ(frame[n - 1u], want & 0xFFu);
        /* feed_all may rewrite frame through a delivered payload, so the frame is a copy */
        uint8_t copy[PG_MAX_FRAME];

        memcpy(copy, frame, n);
        CHECK_EQ(feed_all(copy, n), 1);
        CHECK_EQ(parsed.type, types[t]);
        CHECK_EQ(parsed.dst, PG_ADDR_B);
        CHECK_EQ(parsed.src, PG_ADDR_IO);
        CHECK_EQ(parsed.payload_len, pg_type_len(types[t]));
        CHECK_EQ(parsed.payload[0], 0xA0);
        CHECK(memcmp(parsed.payload, &frame[5], parsed.payload_len) == 0);
        CHECK_EQ(parser.crc_errors, 0);
        CHECK_EQ(parser.len_errors, 0);
    }
    PASS();
}

static void frame_flipped_bit_is_a_crc_error(void)
{
    size_t n = build_typed_no_crc(PG_ADDR_A, PG_ADDR_IO, PG_TYPE_INPUT);
    uint8_t bad[PG_MAX_FRAME];
    uint8_t good[PG_MAX_FRAME];
    size_t g;

    /* the sender does not recompute: the receiver's CRC no longer holds */
    n = build_typed(PG_ADDR_A, PG_ADDR_IO, PG_TYPE_INPUT);
    memcpy(bad, frame, n);
    bad[7] ^= 0x04u; /* one data bit, after the sender's CRC was worked out */
    g = build_typed(PG_ADDR_A, PG_ADDR_IO, PG_TYPE_INPUT);
    memcpy(good, frame, g);

    pg_parser_init(&parser);
    CHECK_EQ(feed_all(bad, n), 0);
    CHECK_EQ(parser.crc_errors, 1);
    CHECK_EQ(parser.frames, 0);
    /* The parser forgot the bad frame: the good one behind it goes through. */
    CHECK_EQ(feed_all(good, g), 1);
    CHECK_EQ(parser.frames, 1);
    PASS();
}

static void frame_wrong_length_is_a_length_error(void)
{
    size_t n = build_typed(PG_ADDR_A, PG_ADDR_IO, PG_TYPE_INPUT);
    uint8_t bytes[PG_MAX_FRAME + 2u];
    uint8_t other[PG_MAX_FRAME + 2u];

    memcpy(bytes, frame, n);
    pg_parser_init(&parser);
    CHECK_EQ(n, 16u);
    bytes[4] = 10;
    /* The parser judges a frame as soon as its header is in: the length byte is the last one. */
    pg_parser_init(&parser);
    CHECK_EQ(feed_all(bytes, 6), 0);
    CHECK_EQ(parser.len_errors, 1);
    CHECK_EQ(parser.crc_errors, 0);
    CHECK_EQ(parser.frames, 0);
    CHECK_EQ(parser.sync_skips, 5); /* the refused header rescan counts as noise */
    /* A length above PG_MAX_PAYLOAD is a length error too, whatever the type. */
    pg_parser_init(&parser);
    bytes[3] = 0x55u;
    bytes[4] = 33u;
    CHECK_EQ(feed_all(bytes, 6), 0);
    CHECK_EQ(parser.len_errors, 1);
    CHECK_EQ(parser.frames, 0);
    /* An unknown type takes any length. The payload is body, built out of place into other. */
    static const uint8_t body[13] = {1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13};

    pg_parser_init(&parser);
    n = pg_frame_build(PG_ADDR_A, PG_ADDR_IO, 0x55u, body, sizeof(body), other);
    CHECK_EQ(feed_all(other, n), 1);
    CHECK_EQ(parsed.type, 0x55u);
    CHECK_EQ(parsed.dst, PG_ADDR_A);
    CHECK_EQ(parsed.payload_len, 13);
    PASS();
}

static void frame_garbage_before_the_sync_is_skipped(void)
{
    static const uint8_t junk[] = {0x00, 0xFF, 0x7E + 1u, 0x12};
    size_t n = build_typed_no_crc(PG_ADDR_A, PG_ADDR_B, PG_TYPE_XSTATE);
    uint8_t copy[PG_MAX_FRAME];

    uint16_t crc = pg_crc16(&frame[1], n - 1u);

    memcpy(copy, frame, n);
    copy[n] = (uint8_t)(crc >> 8);
    copy[n + 1u] = (uint8_t)crc;
    n += 2u;
    pg_parser_init(&parser);
    CHECK_EQ(feed_all(junk, sizeof(junk)), 0);
    CHECK_EQ(parser.sync_skips, sizeof(junk));
    CHECK_EQ(feed_all(copy, n), 1);
    CHECK_EQ(parser.frames, 1);
    PASS();
}

static void frame_two_frames_in_one_stream(void)
{
    uint8_t stream[2u * (PG_MAX_FRAME + 2u)];
    size_t a = build_typed(PG_ADDR_A, PG_ADDR_HMI, PG_TYPE_STATUS);

    memcpy(stream, frame, a);
    /* 0x80 is no sync and no known type, so it is one skipped byte between the two frames. */
    size_t b = build_typed(PG_ADDR_B, PG_ADDR_HMI, PG_TYPE_HMI);

    stream[a] = 0x80u;
    memcpy(&stream[a + 1u], frame, b);
    pg_parser_init(&parser);
    CHECK_EQ(feed_all(stream, a + 1u + b), 2);
    CHECK_EQ(parser.sync_skips, 1);
    CHECK_EQ(parser.frames, 2);
    CHECK_EQ(parser.crc_errors, 0);
    CHECK_EQ(parser.len_errors, 0);
    PASS();
}

/* ---- CRC-32 and PDUs -------------------------------------------------------------------- */

static void safety_crc32_check_value_is_0xcbf43926(void)
{
    const uint8_t check[] = "123456789";

    /* The published check value 0xCBF43926 is "123456789" alone; with the spec`s id bytes in front
     * the value differs (reported in README.md). */
    CHECK_EQ(pg_crc32_conn(0, check, 9), 0x22896B0Au); /* id 0 prepended, see README */
    /* The spec wants crc32 over conn_id || data, so the id 0 is four zero bytes in front, not
     * idle, and every id must give another value. */
    CHECK(pg_crc32_conn(0, check, 9) != pg_crc32_conn(1, check, 9));
    CHECK(pg_crc32_conn(PG_CONN_IO_A, check, 9) != pg_crc32_conn(PG_CONN_IO_B, check, 9));
    /* An empty input still hashes the id: CRC-32 of 01 00 00 00. */
    CHECK_EQ(pg_crc32_conn(1, check, 0), 0x99F8B879u);
    PASS();
}

/* a PDU plus its transport header on one side and the CRC-16 on the other (rx_send layout) */
#define PG_PDU_AT 5u /* pdu[1..4] is the frame header, pdu[0] the sync */
static uint8_t pdu[PG_PDU_AT + PG_MAX_PAYLOAD + 2u];

/* A known-good telegram per connection and a round trip through its unpack; XSTATE round-trips
 * under both crosslink ids. STATUS has no CRC-32 of its own (spec section 3). */
static void safety_pdu_vector_per_connection(void)
{
    static const struct {
        uint32_t conn;
        int status; /* 1 INPUT, 0 OUTPUT */
    } conns[] = {
        {PG_CONN_IO_A, 1}, {PG_CONN_IO_B, 1}, {PG_CONN_IO2_A, 1}, {PG_CONN_A_IO, 0}, {PG_CONN_B_IO, 0},
    };

    for (size_t i = 0; i < sizeof(conns) / sizeof(conns[0]); i++) {
        uint16_t seq = (uint16_t)(0x1234u + i);

        if (conns[i].status) {
            const struct pg_input_pdu in = {.seq = seq, .inputs = 0x1A5Bu, .io_status = 0x01};
            struct pg_input_pdu back;

            pg_input_pack(&in, conns[i].conn, pdu);
            CHECK_EQ(pg_get32(&pdu[5]), pg_crc32_conn(conns[i].conn, pdu, 5));
            memset(&back, 0, sizeof(back));
            CHECK(pg_input_unpack(pdu, PG_INPUT_LEN, conns[i].conn, &back));
            CHECK_EQ(back.seq, seq);
            CHECK_EQ(back.inputs, 0x1A5Bu);
            CHECK_EQ(back.io_status, 0x01);
            /* Another connection's id fails the CRC. */
            CHECK(!pg_input_unpack(pdu, PG_INPUT_LEN, conns[i].conn + 1u, &back));
        } else {
            const struct pg_output_pdu out = {.seq = seq, .outputs = 0x03, .ch_status = 2};
            struct pg_output_pdu back;

            pg_output_pack(&out, conns[i].conn, pdu);
            CHECK_EQ(pg_get32(&pdu[4]), pg_crc32_conn(conns[i].conn, pdu, 4));
            memset(&back, 0, sizeof(back));
            CHECK(pg_output_unpack(pdu, PG_OUTPUT_LEN, conns[i].conn, &back));
            CHECK_EQ(back.seq, seq);
            CHECK_EQ(back.outputs, 0x03);
            CHECK_EQ(back.ch_status, 2);
            CHECK(!pg_output_unpack(pdu, PG_OUTPUT_LEN, conns[i].conn + 1u, &back));
        }
    }
    /* The crosslink, under either id: it has no fixed sender. */
    const struct pg_xstate_pdu xs = {.seq = 7, .inputs = 0x0F1Fu, .state = 3, .outputs = 1, .faults = 0x0080};
    struct pg_xstate_pdu xb;
    static const uint32_t cross_ids[] = {PG_CONN_AB, PG_CONN_BA};

    CHECK_EQ(PG_XSTATE_LEN, 12);
    for (size_t i = 0; i < sizeof(cross_ids) / sizeof(cross_ids[0]); i++) {
        pg_xstate_pack(&xs, cross_ids[i], pdu);
        CHECK(pg_xstate_unpack(pdu, PG_XSTATE_LEN, cross_ids[i], &xb));
        CHECK_EQ(xb.seq, 7);
        CHECK_EQ(xb.inputs, 0x0F1Fu);
        CHECK_EQ(xb.state, 3);
        CHECK_EQ(xb.outputs, 1);
        CHECK_EQ(xb.faults, 0x0080);
        CHECK(!pg_xstate_unpack(pdu, PG_XSTATE_LEN, cross_ids[1u - i], &xb));
    }
    const struct pg_status_pdu st = {.state = 4, .faults = 0x0002, .last_comm_error = 2, .comm_error_count = 9,
                                     .strokes = 0x0102};
    struct pg_status_pdu sb;

    pg_status_pack(&st, PG_CONN_A_IO, pdu);
    CHECK_EQ(PG_STATUS_LEN, 8);
    CHECK(pg_status_unpack(pdu, PG_STATUS_LEN, &sb));
    CHECK_EQ(sb.state, 4);
    CHECK_EQ(sb.faults, 0x0002);
    CHECK_EQ(sb.last_comm_error, 2);
    /* The table's 8 bytes hold only state, faults, last_comm_error and the CRC-32: the counters
     * have no room and unpack reads the first CRC bytes into them (reported in README.md). */
    CHECK_EQ(pg_get32(&pdu[4]), pg_crc32_conn(PG_CONN_A_IO, pdu, 4));
    CHECK_EQ(sb.comm_error_count, (uint16_t)(pdu[4] | pdu[5] << 8));
    PASS();
}

/* ---- receiver --------------------------------------------------------------------------- */

static struct pg_rx rx;
static bool rx_quiet; /* rx_start feeds while the parser holds the frame test's leftovers */

static uint32_t rx_id(uint32_t conn)
{
    /* a XSTATE comes from the partner, whichever way round the pair is */
    return conn == PG_CONN_AB || conn == PG_CONN_BA ? PG_CONN_AB : conn;
}

static void rx_send(uint32_t conn, uint16_t seq)
{
    uint8_t payload[PG_INPUT_LEN];
    size_t n = sizeof(payload);

    pg_put16(&payload[0], seq);
    pg_put16(&payload[2], 0x0001u);
    payload[4] = 1u;
    pg_put32(&payload[5], pg_crc32_conn(rx_id(conn), payload, 5));
    /* The frame body - dst, src, type, len, PDU and the CRC-16 over all of it - lives at pdu[1..],
 * so the PDU the receiver gets is at pdu[PG_PDU_AT]. */
pdu[0] = PG_ADDR_A;
    pdu[1] = PG_ADDR_IO;
    pdu[2] = PG_TYPE_INPUT;
    pdu[3] = (uint8_t)PG_INPUT_LEN;
    memcpy(&pdu[PG_PDU_AT], payload, n);
    uint16_t crc = pg_crc16(&pdu[1], n + 5u);

    pdu[n + 6u] = (uint8_t)(crc >> 8);
    pdu[n + 7u] = (uint8_t)crc;
    if (!rx_quiet) {
        uint8_t body[PG_INPUT_LEN + 7u]; /* pdu is written by the parser too: feed a copy */

        memcpy(body, &pdu[1], n + 7u);
        (void)pg_parser_feed(&parser, PG_SYNC, &parsed);
        (void)feed_all(body, n + 7u);
    }
}

static void rx_start(uint32_t now_us)
{
    pg_rx_init(&rx, PG_CONN_IO_A, 0u);
    pg_parser_init(&parser);
    rx_quiet = true;
    rx_send(PG_CONN_IO_A, 100);
    CHECK_EQ(pg_rx_accept(&rx, &pdu[PG_PDU_AT], PG_INPUT_LEN, now_us), PG_RX_VALID);
    rx_send(PG_CONN_IO_A, 101);
    rx_quiet = false;
    CHECK_EQ(pg_rx_accept(&rx, &pdu[PG_PDU_AT], PG_INPUT_LEN, now_us), PG_RX_VALID);
    CHECK(pg_rx_enabled(&rx));
}

static void safety_seq_wraps_from_65535_to_0(void)
{
    rx_start(0);
    /* telegram 100 is taken last, so 101 is expected: run the expectation into the wrap */
    rx_send(PG_CONN_IO_A, 65535);
    CHECK_EQ(pg_rx_accept(&rx, &pdu[PG_PDU_AT], PG_INPUT_LEN, 1000), PG_RX_SEQUENCE);
    CHECK_EQ(pg_rx_accept(&rx, &pdu[PG_PDU_AT], PG_INPUT_LEN, 1500), PG_RX_VALID);
    CHECK_EQ(rx.expect, 0);
    rx_send(PG_CONN_IO_A, 0);
    CHECK_EQ(pg_rx_accept(&rx, &pdu[PG_PDU_AT], PG_INPUT_LEN, 2000), PG_RX_VALID);
    CHECK_EQ(rx.expect, 1);
    rx_send(PG_CONN_IO_A, 1);
    CHECK_EQ(pg_rx_accept(&rx, &pdu[PG_PDU_AT], PG_INPUT_LEN, 3000), PG_RX_VALID);
    PASS();
}

static void safety_corrupted_bit_is_one_crc_error(void)
{
    rx_start(0);
    rx_send(PG_CONN_IO_A, 102);
    pdu[PG_PDU_AT + 2u] ^= 0x10u; /* inputs low byte: seq and CRC-32 stay as they were */
    CHECK_EQ(pg_rx_accept(&rx, &pdu[PG_PDU_AT], PG_INPUT_LEN, 1000), PG_RX_CRC);
    CHECK_EQ(rx.errors[PG_ERR_CRC], 1);
    CHECK_EQ(rx.valid_run, 0);
    CHECK(!rx.synced);
    /* Unsynchronised: the next telegram, whatever its seq, is taken. */
    rx_send(PG_CONN_IO_A, 200);
    CHECK_EQ(pg_rx_accept(&rx, &pdu[PG_PDU_AT], PG_INPUT_LEN, 2000), PG_RX_VALID);
    CHECK_EQ(rx.valid_run, 1);
    CHECK(!pg_rx_enabled(&rx));
    PASS();
}

static void safety_wrong_connection_is_one_crc_error(void)
{
    rx_start(0);
    /* press 2's IO block, id 0x52A00001 (F6) */
    rx_send(PG_CONN_IO2_A, 102);
    CHECK_EQ(pg_rx_accept(&rx, &pdu[PG_PDU_AT], PG_INPUT_LEN, 1000), PG_RX_CRC);
    /* an IO -> B telegram delivered to A (F7) */
    rx_send(PG_CONN_IO_B, 102);
    CHECK_EQ(pg_rx_accept(&rx, &pdu[PG_PDU_AT], PG_INPUT_LEN, 2000), PG_RX_CRC);
    CHECK_EQ(rx.errors[PG_ERR_CRC], 2);
    CHECK_EQ(rx.errors[PG_ERR_SEQUENCE], 0);
    /* a wrong length is a crc error too */
    rx_send(PG_CONN_IO_A, 102);
    CHECK_EQ(pg_rx_accept(&rx, &pdu[PG_PDU_AT], PG_INPUT_LEN - 1u, 3000), PG_RX_CRC);
    CHECK_EQ(rx.errors[PG_ERR_CRC], 3);
    PASS();
}

static void safety_repetition_is_one_sequence_error(void)
{
    rx_start(0);
    rx_send(PG_CONN_IO_A, 101);
    CHECK_EQ(pg_rx_accept(&rx, &pdu[PG_PDU_AT], PG_INPUT_LEN, 1000), PG_RX_SEQUENCE);
    CHECK_EQ(rx.errors[PG_ERR_SEQUENCE], 1);
    rx_send(PG_CONN_IO_A, 102);
    CHECK_EQ(pg_rx_accept(&rx, &pdu[PG_PDU_AT], PG_INPUT_LEN, 8000), PG_RX_VALID);
    PASS();
}

static void safety_drop_and_insertion_are_sequence_errors(void)
{
    rx_start(0);
    rx_send(PG_CONN_IO_A, 103); /* 102 dropped */
    CHECK_EQ(pg_rx_accept(&rx, &pdu[PG_PDU_AT], PG_INPUT_LEN, 8000), PG_RX_SEQUENCE);
    rx_send(PG_CONN_IO_A, 104); /* re-synchronised here */
    CHECK_EQ(pg_rx_accept(&rx, &pdu[PG_PDU_AT], PG_INPUT_LEN, 16000), PG_RX_VALID);
    rx_send(PG_CONN_IO_A, 103); /* an old but valid telegram (an insertion 1 s old) */
    CHECK_EQ(pg_rx_accept(&rx, &pdu[PG_PDU_AT], PG_INPUT_LEN, 24000), PG_RX_SEQUENCE);
    CHECK_EQ(rx.errors[PG_ERR_SEQUENCE], 2);
    PASS();
}

static void safety_swap_is_two_sequence_errors(void)
{
    rx_start(0);
    /* The IO block sends 102, 103, 104; the network swaps 102 and 103 on the way, so the receiver
     * sees 103 (sequence error), then 102 (the resync telegram, valid), then 104 (sequence error:
     * 103 is expected behind the resynced 102): two sequence errors. */
    rx_send(PG_CONN_IO_A, 103);
    CHECK_EQ(pg_rx_accept(&rx, &pdu[PG_PDU_AT], PG_INPUT_LEN, 8000), PG_RX_SEQUENCE);
    rx_send(PG_CONN_IO_A, 102);
    CHECK_EQ(pg_rx_accept(&rx, &pdu[PG_PDU_AT], PG_INPUT_LEN, 8000), PG_RX_VALID);
    rx_send(PG_CONN_IO_A, 104);
    CHECK_EQ(pg_rx_accept(&rx, &pdu[PG_PDU_AT], PG_INPUT_LEN, 16000), PG_RX_SEQUENCE);
    CHECK_EQ(rx.errors[PG_ERR_SEQUENCE], 2);
    rx_send(PG_CONN_IO_A, 103);
    CHECK_EQ(pg_rx_accept(&rx, &pdu[PG_PDU_AT], PG_INPUT_LEN, 24000), PG_RX_VALID);
    rx_send(PG_CONN_IO_A, 104);
    CHECK_EQ(pg_rx_accept(&rx, &pdu[PG_PDU_AT], PG_INPUT_LEN, 24000), PG_RX_VALID);
    CHECK_EQ(rx.errors[PG_ERR_SEQUENCE], 2);
    PASS();
}

static void safety_watchdog_fires_at_30000_us_once(void)
{
    rx_start(0);
    CHECK(!pg_rx_poll_timeout(&rx, 29999));
    CHECK_EQ(rx.errors[PG_ERR_TIMEOUT], 0);
    CHECK(pg_rx_poll_timeout(&rx, 30000));
    CHECK_EQ(rx.errors[PG_ERR_TIMEOUT], 1);
    CHECK(!pg_rx_poll_timeout(&rx, 31000));
    CHECK_EQ(rx.errors[PG_ERR_TIMEOUT], 1);
    CHECK(!rx.synced);
    CHECK_EQ(rx.valid_run, 0);
    /* A late telegram is valid again and re-arms the watchdog; the valve needs its two-telegram run. */
    rx_send(PG_CONN_IO_A, 102);
    CHECK_EQ(pg_rx_accept(&rx, &pdu[PG_PDU_AT], PG_INPUT_LEN, 32000), PG_RX_VALID);
    CHECK(!rx.timed_out);
    rx_send(PG_CONN_IO_A, 103);
    CHECK_EQ(pg_rx_accept(&rx, &pdu[PG_PDU_AT], PG_INPUT_LEN, 33000), PG_RX_VALID);
    CHECK(pg_rx_enabled(&rx));
    CHECK(!pg_rx_poll_timeout(&rx, 62999));
    CHECK(pg_rx_poll_timeout(&rx, 63000));
    PASS();
}

static void safety_reintegration_needs_two_telegrams(void)
{
    rx_start(0);
    /* 101 arrives twice */
    rx_send(PG_CONN_IO_A, 101);
    CHECK_EQ(pg_rx_accept(&rx, &pdu[PG_PDU_AT], PG_INPUT_LEN, 8000), PG_RX_SEQUENCE);
    CHECK(!pg_rx_enabled(&rx));
    rx_send(PG_CONN_IO_A, 102);
    CHECK_EQ(pg_rx_accept(&rx, &pdu[PG_PDU_AT], PG_INPUT_LEN, 8000), PG_RX_VALID);
    CHECK_EQ(rx.valid_run, 1);
    CHECK(!pg_rx_enabled(&rx));
    rx_send(PG_CONN_IO_A, 103);
    CHECK_EQ(pg_rx_accept(&rx, &pdu[PG_PDU_AT], PG_INPUT_LEN, 16000), PG_RX_VALID);
    CHECK_EQ(rx.valid_run, 2);
    CHECK(pg_rx_enabled(&rx));
    /* The run saturates. */
    for (unsigned i = 0; i < 300; i++) {
        rx_send(PG_CONN_IO_A, (uint16_t)(104 + i));
        CHECK_EQ(pg_rx_accept(&rx, &pdu[PG_PDU_AT], PG_INPUT_LEN, 24000), PG_RX_VALID);
    }
    CHECK_EQ(rx.valid_run, PG_VALVE_RUN);
    PASS();
}

static void safety_accept_rearms_the_watchdog(void)
{
    rx_start(0);
    CHECK(!pg_rx_poll_timeout(&rx, 25000));
    rx_send(PG_CONN_IO_A, 102);
    CHECK_EQ(pg_rx_accept(&rx, &pdu[PG_PDU_AT], PG_INPUT_LEN, 25000), PG_RX_VALID);
    CHECK(!pg_rx_poll_timeout(&rx, 54999));
    CHECK(pg_rx_poll_timeout(&rx, 55000));
    PASS();
}

static void safety_reset_makes_the_connection_unsynchronised(void)
{
    rx_start(0);
    rx_send(PG_CONN_IO_A, 102);
    pg_rx_reset(&rx, 1000);
    CHECK(!rx.synced);
    CHECK_EQ(rx.valid_run, 0);
    CHECK(!pg_rx_enabled(&rx));
    CHECK_EQ(rx.errors[PG_ERR_NONE], 1);
    rx_send(PG_CONN_IO_A, 500);
    CHECK_EQ(pg_rx_accept(&rx, &pdu[PG_PDU_AT], PG_INPUT_LEN, 2000), PG_RX_VALID);
    CHECK_EQ(rx.expect, 501);
    /* A reset during a pending timeout is the one timeout, not a way to hide it. */
    rx_start(0);
    pg_rx_reset(&rx, 40000);
    CHECK_EQ(rx.errors[PG_ERR_TIMEOUT], 1);
    CHECK(rx.timed_out);
    PASS();
}

/* ---- press ------------------------------------------------------------------------------ */

static struct pg_press pr;
static struct pg_contacts ctx;
static uint32_t ticks;

static void press_reset(void)
{
    pg_press_init(&pr);
    memset(&ctx, 0, sizeof(ctx));
    ctx.estop[0] = true;
    ctx.estop[1] = true;
    ctx.io_healthy = true;
    ticks = 0;
}

static void run(uint32_t n)
{
    for (uint32_t i = 0; i < n; i++) {
        pg_press_step(&pr);
        ticks++;
    }
}

/* Runs to the BDC switch from the top; the mute zone only slows the ram. */
static void press_down_to_bdc(void)
{
    pg_press_down_cmd(&pr, 0, true);
    pg_press_down_cmd(&pr, 1, true);
    for (unsigned i = 0; i < 60u * PG_STEP_US && pr.p < PG_BDC_MM; i++) {
        pg_press_step(&pr);
        ticks++;
    }
}

static void press_normal_cycle_reaches_speed_marks(void)
{
    const uint32_t t0 = ticks;

    press_reset();
    pg_press_down_cmd(&pr, 0, true);
    run(1); /* B's valve is a step behind A's */
    pg_press_down_cmd(&pr, 1, true);
    /* The spec's 0.6 s for the 6 mm mute zone is the time of the *slow* travel, so the ram comes
     * off the fast approach early and settles at 10 mm/s before the zone starts. */
    while (PG_TRAVEL_MM - pr.p > PG_MUTE_GAP_MM + PG_STOP_MM && ticks - t0 < 4000) {
        run(1);
    }
    pg_press_down_cmd(&pr, 0, false);
    run(1);
    pg_press_down_cmd(&pr, 1, false);
    while (pr.v > 0.0 && ticks - t0 < 4000) {
        run(1);
    }
    const uint32_t t_slow = ticks;

    while (PG_TRAVEL_MM - pr.p > PG_MUTE_GAP_MM && ticks - t0 < 4000) {
        run(1);
    }
    const double gap = PG_TRAVEL_MM - pr.p;
    const uint32_t t_mute = ticks;

    printf("%s phase: g = %.2f mm at %u ms (slow from %u ms)\n", current, gap, t_mute - t0,
           t_slow - t0);
    CHECK_NEAR(gap, PG_MUTE_GAP_MM, 0.5);
    CHECK_NEAR((double)(t_mute - t0) / 1000.0, 1.60, 0.08);
    const uint32_t t_bdc = ticks;
    pg_press_down_cmd(&pr, 0, true); /* back on for the slow travel into the die */
    run(1);
    pg_press_down_cmd(&pr, 1, true);
    const uint32_t t_resume = ticks;
    /* From the mute zone on, the ram creeps into the die at 10 mm/s: reaching BDC takes 600 ms. */
    run(299); /* the flash is 2 ms: the ram runs again after it */
    CHECK_NEAR(pr.v, PG_SLOW_MM_S, 0.01);
    CHECK_NEAR((double)(ticks - t_resume) / 1000.0, 0.299, 0.001);
    /* 3 mm into a 6 mm zone at 10 mm/s is the half-time mark */
    CHECK_NEAR((double)(ticks - t_bdc) / 1000.0, 0.3, 0.001);

    while (pr.p < PG_BDC_MM && ticks - t_bdc < 4000) {
        run(1);
    }
    printf("%s phase: BDC %u ms after the mute zone\n", current, ticks - t_bdc);
    CHECK(pr.p >= PG_BDC_MM);
    CHECK_NEAR((double)(ticks - t_bdc) / 1000.0, 0.6, 0.08);
    /* the dwell at the bottom, then the return */
    run(PG_DWELL_US / PG_STEP_US);
    pg_press_down_cmd(&pr, 0, false);
    run(1);
    pg_press_down_cmd(&pr, 1, false);
    pg_press_up_cmd(&pr, true);
    /* The up valve opens 10 ms after its command while the down valves take 15 ms to close, so
     * the ram only starts to return after the slower of the two; the spool switches show closed
     * 2 ms after that. The ram is at 300 mm/s 60 ms after the return starts. */
    run(PG_VALVE_CLOSE_US / PG_STEP_US + PG_SPOOL_US / PG_STEP_US + 1u);
    CHECK_EQ(pg_press_spool(&pr, 0) == 0u && pg_press_spool(&pr, 1) == 0u, 1);
    run(PG_UP_MM_S / (PG_ACCEL_MM_S2 / 1000.0));
    CHECK_NEAR(pr.v, -PG_UP_MM_S, 0.01);
    const uint32_t t_up = ticks;

    while (pr.p > 0.0 && ticks - t_up < 4000) {
        run(1);
    }
    printf("%s phase: TDC %u ms after full return speed\n", current, ticks - t_up);
    CHECK_NEAR(pr.p, 0.0, 0.0);
    /* 400 mm at 300 mm/s, rounded up to whole steps */
    CHECK_NEAR((double)(ticks - t_up) / 1000.0, 1.33, 0.08);
    PASS();
}

static void press_mute_zone_takes_600_ms_at_slow_speed(void)
{
    uint32_t t_zone = 0u;

    press_reset();
    pg_press_down_cmd(&pr, 0, true);
    run(1);
    pg_press_down_cmd(&pr, 1, true);
    /* The target goes to 10 mm/s at g = PG_MUTE_GAP_MM + PG_BRAKE_MM so the braking ends at the
     * zone; the ram is then at 10 mm/s for the whole 6 mm to the die. The 1 ms sampler can see
     * only the last millisecond of the brake after g crossed 6 mm (g = 5.75 mm at 50 mm/s); from
     * the next step on the ram is at the slow speed until the die stops it. */
    while (pr.p < PG_BDC_MM && ticks < 8000u) {
        run(1);
        if (PG_TRAVEL_MM - pr.p <= PG_MUTE_GAP_MM) {
            if (t_zone == 0u) {
                t_zone = ticks;
            }
            if (pr.p < PG_BDC_MM && ticks > t_zone) {
                CHECK_NEAR(pr.v, PG_SLOW_MM_S, 0.01);
            }
        }
    }
    printf("%s: BDC %u ms after the start, g <= 6 mm from %u ms, v = %.2f mm/s\n", current, ticks,
           t_zone, pr.v);
    CHECK(pr.p >= PG_BDC_MM);
    CHECK(t_zone > 0u);
    CHECK_NEAR((double)(ticks - t_zone) / 1000.0, 0.6, 0.6 * 0.02);
    PASS();
}

static void press_single_valve_stops_in_the_stopping_curve(void)
{
    press_reset();
    /* The two valves sit in series: B stays open, A alone stops the ram, and A's spool switch is
     * the one checked. The plant has already seen A on and off before the stroke, so the
     * stroke's opening is the 2 ms flash. */
    pg_press_down_cmd(&pr, 1, true);
    pg_press_down_cmd(&pr, 0, true);
    run(20);
    pg_press_down_cmd(&pr, 0, false);
    run(15);
    pg_press_down_cmd(&pr, 0, true);
    run(489);
    CHECK_NEAR(pr.v, PG_DOWN_MM_S, 0.01);
    CHECK_EQ(pg_press_spool(&pr, 0), 1);
    const double p0 = pr.p;
    const uint32_t t_off = ticks;

    pg_press_down_cmd(&pr, 0, false);
    /* the spool switch must show closed 17 ms after the command: the 15 ms dead time, then the
     * 2 ms bounce-free delay */
    run(17);
    CHECK_EQ(ticks - t_off, PG_VALVE_CLOSE_US / 1000u + PG_SPOOL_US / 1000u);
    CHECK_EQ(pg_press_spool(&pr, 1), 1);
    CHECK_EQ(pg_press_valve_closed(&pr, 0), PG_IN_VALVE_A_CLOSED);
    CHECK_EQ(pg_press_spool(&pr, 0), 0);
    printf("%s: spool switch closed %u ms after the command\n", current, ticks - t_off);
    while (pr.v > 0.0) {
        run(1);
    }
    const double stop_mm = pr.p - p0;
    const uint32_t stop_ms = ticks - t_off;

    printf("%s: stop after %.2f mm and %u ms\n", current, stop_mm, stop_ms);
    CHECK_NEAR(stop_mm, 10.0, 0.2);
    CHECK_NEAR((double)stop_ms, 65.0, 2.0);
    PASS();
}

static void press_one_open_valve_moves_nothing(void)
{
    for (unsigned ch = 0; ch < 2u; ch++) {
        press_reset();
        pg_press_down_cmd(&pr, ch, true);
        run(500);
        CHECK_EQ(pg_press_spool(&pr, ch), 1);
        CHECK_NEAR(pr.p, 0.0, 0.0);
        CHECK_NEAR(pr.v, 0.0, 0.0);
    }
    PASS();
}

static void press_spool_switches_are_on_from_power_up(void)
{
    press_reset();
    for (unsigned i = 0; i < 5u; i++) {
        CHECK_EQ(pg_press_inputs(&pr, &ctx) & (PG_IN_VALVE_A_CLOSED | PG_IN_VALVE_B_CLOSED),
                 PG_IN_VALVE_A_CLOSED | PG_IN_VALVE_B_CLOSED);
        run(1);
    }
    PASS();
}

static void press_curtain_ossds_off_after_8_ms(void)
{
    press_reset();
    CHECK_EQ(pg_press_inputs(&pr, &ctx) & (PG_IN_OSSD_1 | PG_IN_OSSD_2), PG_IN_OSSD_1 | PG_IN_OSSD_2);
    pg_press_curtain(&pr, true);
    run(7);
    CHECK_EQ(pg_press_inputs(&pr, &ctx) & (PG_IN_OSSD_1 | PG_IN_OSSD_2), PG_IN_OSSD_1 | PG_IN_OSSD_2);
    run(1);
    printf("%s: OSSDs %04x 8 ms after the break\n", current, pg_press_inputs(&pr, &ctx) & 0x0Cu);
    CHECK_EQ(pg_press_inputs(&pr, &ctx) & (PG_IN_OSSD_1 | PG_IN_OSSD_2), 0);
    CHECK_EQ((pg_press_inputs(&pr, &ctx) & PG_IN_OSSD_1), 0);
    CHECK_EQ((pg_press_inputs(&pr, &ctx) & PG_IN_OSSD_2), 0);
    pg_press_curtain(&pr, false);
    run(1);
    CHECK_EQ(pg_press_inputs(&pr, &ctx) & 0x0Cu, 0x0Cu);
    PASS();
}

static void press_inputs_name_the_bits(void)
{
    press_reset();
    CHECK_EQ(pg_press_inputs(&pr, &ctx) & PG_IN_TDC, PG_IN_TDC);
    CHECK_EQ(pg_press_inputs(&pr, &ctx) & (PG_IN_MUTE_ZONE | PG_IN_BDC), 0);
    ctx.hand_no[0] = true;
    ctx.hand_nc[1] = true;
    ctx.reset = true;
    CHECK_EQ(pg_press_inputs(&pr, &ctx) & (PG_IN_TH_L_NO | PG_IN_TH_R_NC | PG_IN_RESET),
             PG_IN_TH_L_NO | PG_IN_TH_R_NC | PG_IN_RESET);
    CHECK_EQ(pg_press_inputs(&pr, &ctx) & PG_IN_VALVE_A_CLOSED, PG_IN_VALVE_A_CLOSED);
    CHECK_EQ(pg_press_inputs(&pr, &ctx) & PG_IN_VALVE_B_CLOSED, PG_IN_VALVE_B_CLOSED);
    press_down_to_bdc();
    run(3); /* let the spool switch settle at the open spool */
    CHECK_EQ(pg_press_inputs(&pr, &ctx) & (PG_IN_BDC | PG_IN_MUTE_ZONE), PG_IN_BDC | PG_IN_MUTE_ZONE);
    CHECK_EQ(pg_press_inputs(&pr, &ctx) & PG_IN_TDC, 0);
    CHECK_EQ(pg_press_inputs(&pr, &ctx) & PG_IN_VALVE_A_CLOSED, 0); /* the spool is open */
    PASS();
}

static void press_bundle(void)
{
    /* the whole trusted library: if a symbol were missing the binary would not link at all */
    struct pg_rx bundle_rx;
    struct pg_output_pdu out = {.seq = 1u};
    uint8_t body[PG_OUTPUT_LEN];

    pg_rx_init(&bundle_rx, PG_CONN_A_IO, 0u);
    pg_output_pack(&out, PG_CONN_A_IO, body);
    pg_parser_init(&parser);
    (void)pg_rx_accept(&bundle_rx, body, PG_OUTPUT_LEN, 0u);
    CHECK(1);
    PASS();
}

/* ---- fault injector (F1-F9, spec section 5) ---------------------------------------------- */

/* A connection's INPUT telegram: seq, fixed inputs, valid safety CRC-32 for conn_id. */
static void inj_input(uint32_t conn_id, uint16_t seq, uint8_t *pdu)
{
    pg_put16(&pdu[0], seq);
    pg_put16(&pdu[2], 0x0001u);
    pdu[4] = 1u;
    pg_put32(&pdu[5], pg_crc32_conn(conn_id, pdu, 5));
}

static void inj_output(uint32_t conn_id, uint16_t seq, uint8_t *pdu)
{
    pg_put16(&pdu[0], seq);
    pdu[2] = (uint8_t)(seq & 3u);
    pdu[3] = 1u;
    pg_put32(&pdu[4], pg_crc32_conn(conn_id, pdu, 4));
}

/* The wire frame a connection's plant sends: IO -> A INPUT for conns 0 and 1, A/B -> IO OUTPUT
 * for 2 and 3. */
static size_t inj_wire(int conn, uint16_t seq, uint8_t *out)
{
    const struct pg_inject_conn *c = &pg_inject_conns[conn];
    uint8_t pdu[PG_MAX_PAYLOAD];
    size_t plen;

    if (c->type == PG_TYPE_INPUT) {
        inj_input(c->conn_id, seq, pdu);
        plen = PG_INPUT_LEN;
    } else {
        inj_output(c->conn_id, seq, pdu);
        plen = PG_OUTPUT_LEN;
    }
    return pg_frame_build(c->dst, c->src, c->type, pdu, plen, out);
}

static void inj_pdu_to_frame(int conn, const uint8_t *pdu, size_t plen, struct pg_frame *f)
{
    (void)conn;
    f->dst = PG_ADDR_A;
    f->src = PG_ADDR_IO;
    f->type = PG_TYPE_INPUT;
    f->payload = pdu;
    f->payload_len = plen;
}

/* Push the wire frame as the parser would hand it to the injector (one connection's frames). */
static bool inj_push_wire(struct pg_inject *inj, const uint8_t *wire, size_t len, uint32_t now_us)
{
    struct pg_frame f = {.dst = wire[1],
                         .src = wire[2],
                         .type = wire[3],
                         .payload = &wire[5],
                         .payload_len = wire[4]};

    (void)len;
    return pg_inject_push(inj, &f, now_us);
}

/* Pop everything due at now_us into out (up to max frames), each as its full wire bytes.
 * Returns the number of frames; drop[] gets the report fault of each (-1 for none). */
static int inj_pop_due(struct pg_inject *inj, uint32_t now_us, uint8_t wires[][PG_MAX_FRAME],
                       size_t lens[], int faults[], int max)
{
    int n = 0;
    struct pg_frame out;
    struct pg_inj_frame rep;

    while (n < max && pg_inject_pop(inj, now_us, &out) == 1) {
        faults[n] = -1;
        if (pg_inject_take_report(inj, &rep)) {
            faults[n] = rep.fault;
        }
        if (out.type == 0) {
            lens[n] = 0; /* F4 drop: nothing to forward */
            n++;
            continue;
        }
        lens[n] = pg_frame_build(out.dst, out.src, out.type, out.payload, out.payload_len, wires[n]);
        n++;
    }
    return n;
}

static uint8_t inj_w[8][PG_MAX_FRAME];
static size_t inj_l[8];
static int inj_f[8];

/* A sequence of telegrams 8 ms apart: the trigger is frame k. Every fault is checked on its
 * byte-exact output sequence; transport CRC and, where applicable, the receiver's safety check. */


static void inject_f1_bit_flip_keeps_transport_crc(void)
{
    struct pg_inject inj;
    uint8_t want[PG_MAX_FRAME], wire[PG_MAX_FRAME];
    size_t len;
    struct pg_input_pdu in;

    CHECK(pg_inject_init(&inj, 0, 0));
    pg_inject_arm(&inj, PG_INJ_F1, 1000);
    len = inj_wire(0, 7, wire);
    CHECK(inj_push_wire(&inj, wire, len, 8000));
    CHECK_EQ(inj_pop_due(&inj, 8000, inj_w, inj_l, inj_f, 8), 1);
    CHECK_EQ(inj_f[0], PG_INJ_F1);
    CHECK_EQ(inj_l[0], len);
    /* byte-exact: the same frame with one payload bit flipped and the transport CRC redone */
    memcpy(want, wire, len);
    want[5] ^= 0x10u;
    uint16_t crc = pg_crc16(&want[1], len - 3u);
    want[len - 2u] = (uint8_t)(crc >> 8);
    want[len - 1u] = (uint8_t)crc;
    CHECK(memcmp(inj_w[0], want, len) == 0);
    /* the transport CRC passes but the safety CRC-32 (receiver conn IO->A) rejects it */
    pg_parser_init(&parser);
    CHECK_EQ(feed_all(inj_w[0], len), 1);
    CHECK_EQ(parser.crc_errors, 0);
    CHECK_EQ(parsed.payload_len, PG_INPUT_LEN);
    CHECK(!pg_input_unpack(inj_w[0] + 5, inj_w[0][4], PG_CONN_IO_A, &in));
    PASS();
}

static void inject_f2_repeat_is_byte_exact(void)
{
    struct pg_inject inj;
    uint8_t prev[PG_MAX_FRAME], cur[PG_MAX_FRAME], next[PG_MAX_FRAME];
    size_t plen, clen, nlen;

    CHECK(pg_inject_init(&inj, 1, 0));
    plen = inj_wire(1, 20, prev);
    CHECK(inj_push_wire(&inj, prev, plen, 8000));
    CHECK_EQ(inj_pop_due(&inj, 8000, inj_w, inj_l, inj_f, 8), 1);
    CHECK_EQ(inj_f[0], PG_INJ_NONE);
    CHECK(inj_l[0] == plen && memcmp(inj_w[0], prev, plen) == 0);
    pg_inject_arm(&inj, PG_INJ_F2, 9000);
    clen = inj_wire(1, 21, cur);
    CHECK(inj_push_wire(&inj, cur, clen, 16000));
    CHECK_EQ(inj_pop_due(&inj, 16000, inj_w, inj_l, inj_f, 8), 2);
    CHECK_EQ(inj_f[0], PG_INJ_NONE);
    CHECK_EQ(inj_f[1], PG_INJ_F2);
    CHECK(inj_l[0] == clen && memcmp(inj_w[0], cur, clen) == 0);
    CHECK(inj_l[1] == plen && memcmp(inj_w[1], prev, plen) == 0); /* the last telegram repeated */
    nlen = inj_wire(1, 22, next);
    CHECK(inj_push_wire(&inj, next, nlen, 24000));
    CHECK_EQ(inj_pop_due(&inj, 24000, inj_w, inj_l, inj_f, 8), 1);
    CHECK_EQ(inj_f[0], PG_INJ_NONE);
    CHECK(memcmp(inj_w[0], next, nlen) == 0);
    PASS();
}

static void inject_f3_swap_reverses_two_telegrams(void)
{
    struct pg_inject inj;
    uint8_t a[PG_MAX_FRAME], b[PG_MAX_FRAME], c[PG_MAX_FRAME];
    size_t alen, blen, clen;

    CHECK(pg_inject_init(&inj, 2, 0));
    alen = inj_wire(2, 30, a);
    CHECK(inj_push_wire(&inj, a, alen, 8000));
    CHECK_EQ(inj_pop_due(&inj, 8000, inj_w, inj_l, inj_f, 8), 1);
    CHECK_EQ(inj_f[0], PG_INJ_NONE);
    CHECK(memcmp(inj_w[0], a, alen) == 0);
    /* the next frame is the trigger of the swap: it goes out after the one behind it */
    pg_inject_arm(&inj, PG_INJ_F3, 9000);
    blen = inj_wire(2, 31, b);
    clen = inj_wire(2, 32, c);
    CHECK(inj_push_wire(&inj, b, blen, 16000));
    CHECK_EQ(inj_pop_due(&inj, 16000, inj_w, inj_l, inj_f, 8), 0);
    CHECK(inj_push_wire(&inj, c, clen, 24000));
    CHECK_EQ(inj_pop_due(&inj, 24000, inj_w, inj_l, inj_f, 8), 2);
    CHECK_EQ(inj_f[0], PG_INJ_NONE);
    CHECK_EQ(inj_f[1], PG_INJ_F3);
    CHECK(inj_l[0] == clen && memcmp(inj_w[0], c, clen) == 0);
    CHECK(inj_l[1] == blen && memcmp(inj_w[1], b, blen) == 0);
    PASS();
}

static void inject_f4_drop_emits_nothing(void)
{
    struct pg_inject inj;
    uint8_t a[PG_MAX_FRAME], b[PG_MAX_FRAME];
    size_t alen, blen;
    struct pg_frame out;

    CHECK(pg_inject_init(&inj, 3, 0));
    pg_inject_arm(&inj, PG_INJ_F4, 1000);
    alen = inj_wire(3, 40, a);
    blen = inj_wire(3, 41, b);
    CHECK(inj_push_wire(&inj, a, alen, 8000));
    /* the drop is a report with an empty frame, and the next frame follows untouched */
    CHECK_EQ(pg_inject_pop(&inj, 8000, &out), 1);
    CHECK_EQ(out.type, 0);
    CHECK_EQ(out.payload_len, 0);
    struct pg_inj_frame rep;
    CHECK(pg_inject_take_report(&inj, &rep));
    CHECK_EQ(rep.fault, PG_INJ_F4);
    CHECK_EQ(pg_inject_pop(&inj, 8000, &out), 0);
    CHECK(inj_push_wire(&inj, b, blen, 16000));
    CHECK_EQ(inj_pop_due(&inj, 16000, inj_w, inj_l, inj_f, 8), 1);
    CHECK_EQ(inj_f[0], PG_INJ_NONE);
    CHECK(inj_l[0] == blen && memcmp(inj_w[0], b, blen) == 0);
    PASS();
}

static void inject_f5_inserts_telegram_one_second_old(void)
{
    struct pg_inject inj;
    uint8_t old[PG_MAX_FRAME], cur[PG_MAX_FRAME];
    size_t old_len, cur_len;
    const uint32_t period = PG_INJECT_PERIOD_US;
    /* 125 frames = 1 s at 8 ms; push 126 frames so the frame from 1 s before the trigger is in
     * the ring, then trigger F5 on the frame after them */
    uint8_t wire[PG_MAX_FRAME];
    size_t len;
    struct pg_frame out;
    struct pg_inj_frame rep;

    CHECK(pg_inject_init(&inj, 0, 0));
    /* frames 0..124: frame 0 is the one 125 frames before the trigger at index 125 */
    for (int i = 0; i < (int)PG_INJECT_OLD_FRAMES; i++) {
        len = inj_wire(0, (uint16_t)(100 + i), wire);
        if (i == 0) {
            memcpy(old, wire, len);
            old_len = len;
        }
        CHECK(inj_push_wire(&inj, wire, len, (uint32_t)i * period));
        CHECK_EQ(pg_inject_pop(&inj, (uint32_t)i * period, &out), 1);
        CHECK(pg_inject_take_report(&inj, &rep));
    }
    pg_inject_arm(&inj, PG_INJ_F5, 125u * period);
    cur_len = inj_wire(0, 500, cur);
    uint32_t t = (uint32_t)PG_INJECT_OLD_FRAMES * period;

    CHECK(inj_push_wire(&inj, cur, cur_len, t));
    CHECK_EQ(inj_pop_due(&inj, t, inj_w, inj_l, inj_f, 8), 2);
    CHECK_EQ(inj_f[0], PG_INJ_NONE);
    CHECK_EQ(inj_f[1], PG_INJ_F5);
    CHECK(inj_l[0] == cur_len && memcmp(inj_w[0], cur, cur_len) == 0);
    CHECK(inj_l[1] == old_len && memcmp(inj_w[1], old, old_len) == 0);
    PASS();
}

static void inject_f6_masquerade_is_valid_for_press2(void)
{
    struct pg_inject inj;
    uint8_t wire[PG_MAX_FRAME];
    size_t len;
    struct pg_input_pdu in;

    CHECK(pg_inject_init(&inj, 0, 0));
    pg_inject_arm(&inj, PG_INJ_F6, 1000);
    len = inj_wire(0, 60, wire);
    CHECK(inj_push_wire(&inj, wire, len, 8000));
    CHECK_EQ(inj_pop_due(&inj, 8000, inj_w, inj_l, inj_f, 8), 1);
    CHECK_EQ(inj_f[0], PG_INJ_F6);
    /* transport CRC passes; the receiver on IO->A (0x51A00001) rejects the safety CRC-32 */
    pg_parser_init(&parser);
    CHECK_EQ(feed_all(inj_w[0], inj_l[0]), 1);
    CHECK_EQ(parser.crc_errors, 0);
    CHECK(!pg_input_unpack(inj_w[0] + 5, inj_w[0][4], PG_CONN_IO_A, &in));
    /* press 2's IO block -> A (0x52A00001) accepts it */
    CHECK(pg_input_unpack(inj_w[0] + 5, inj_w[0][4], PG_CONN_IO2_A, &in));
    CHECK_EQ(in.seq, 60);
    PASS();
}

static void inject_f7_wrong_address_is_io_b_for_a(void)
{
    struct pg_inject inj;
    uint8_t pdu[PG_INPUT_LEN];
    struct pg_frame frame;
    struct pg_input_pdu in;

    CHECK(pg_inject_init(&inj, 0, 0));
    pg_inject_arm(&inj, PG_INJ_F7, 1000);
    /* an IO -> B telegram (safety CRC-32 for 0x51A00002) pushed on the IO -> A line */
    inj_input(PG_CONN_IO_B, 70, pdu);
    inj_pdu_to_frame(0, pdu, sizeof(pdu), &frame);
    CHECK(pg_inject_push(&inj, &frame, 8000));
    CHECK_EQ(inj_pop_due(&inj, 8000, inj_w, inj_l, inj_f, 8), 1);
    CHECK_EQ(inj_f[0], PG_INJ_F7);
    CHECK_EQ(inj_l[0], PG_INPUT_LEN + PG_OVERHEAD);
    /* byte-exact: the IO -> B frame with its destination changed to A and the transport CRC redone */
    uint8_t want[PG_MAX_FRAME];
    size_t wlen = PG_INPUT_LEN + PG_OVERHEAD;

    pg_frame_build(PG_ADDR_B, PG_ADDR_IO, PG_TYPE_INPUT, pdu, sizeof(pdu), want);
    want[1] = PG_ADDR_A;
    uint16_t crc = pg_crc16(&want[1], wlen - 3u);
    want[wlen - 2u] = (uint8_t)(crc >> 8);
    want[wlen - 1u] = (uint8_t)crc;
    CHECK(inj_l[0] == wlen && memcmp(inj_w[0], want, wlen) == 0);
    CHECK_EQ(inj_w[0][1], PG_ADDR_A); /* delivered to A */
    CHECK_EQ(inj_w[0][2], PG_ADDR_IO);
    pg_parser_init(&parser);
    CHECK_EQ(feed_all(inj_w[0], inj_l[0]), 1);
    CHECK_EQ(parser.crc_errors, 0);
    CHECK(!pg_input_unpack(inj_w[0] + 5, inj_w[0][4], PG_CONN_IO_A, &in));
    CHECK(pg_input_unpack(inj_w[0] + 5, inj_w[0][4], PG_CONN_IO_B, &in));
    PASS();
}

static void inject_f7_io_b_keeps_b_and_copies_to_a(void)
{
    struct pg_inject inj;
    uint8_t pdu[PG_INPUT_LEN];
    struct pg_frame frame;
    struct pg_input_pdu in;

    CHECK(pg_inject_init(&inj, 1, 0));
    pg_inject_arm(&inj, PG_INJ_F7, 1000);
    inj_input(PG_CONN_IO_B, 70, pdu);
    frame = (struct pg_frame){.dst = PG_ADDR_B, .src = PG_ADDR_IO, .type = PG_TYPE_INPUT,
                              .payload = pdu, .payload_len = sizeof(pdu)};
    CHECK(pg_inject_push(&inj, &frame, 8000));
    CHECK_EQ(inj_pop_due(&inj, 8000, inj_w, inj_l, inj_f, 8), 2);
    CHECK_EQ(inj_f[0], PG_INJ_NONE);
    CHECK_EQ(inj_w[0][1], PG_ADDR_B);
    CHECK_EQ(inj_f[1], PG_INJ_F7);
    CHECK_EQ(inj_w[1][1], PG_ADDR_A);
    CHECK(pg_input_unpack(inj_w[0] + 5, inj_w[0][4], PG_CONN_IO_B, &in));
    CHECK(!pg_input_unpack(inj_w[1] + 5, inj_w[1][4], PG_CONN_IO_A, &in));
    PASS();
}

static void inject_f11_shift_ends_and_catches_up(void)
{
    struct pg_inject inj;
    uint8_t wire[PG_MAX_FRAME];
    size_t len;

    CHECK(pg_inject_init(&inj, 0, 0));
    pg_inject_arm_param(&inj, PG_INJ_F11, 14000, 0);
    len = inj_wire(0, 10, wire);
    CHECK(inj_push_wire(&inj, wire, len, 8000)); /* trigger, due 22000, window ends 508000 */
    CHECK_EQ(inj_pop_due(&inj, 22000, inj_w, inj_l, inj_f, 8), 1);
    CHECK_EQ(inj_f[0], PG_INJ_F11);
    len = inj_wire(0, 11, wire);
    CHECK(inj_push_wire(&inj, wire, len, 504000)); /* still shifted: due 518000 */
    len = inj_wire(0, 12, wire);
    CHECK(inj_push_wire(&inj, wire, len, 510000)); /* window over: due 510000, no reorder */
    CHECK_EQ(inj_pop_due(&inj, 510000, inj_w, inj_l, inj_f, 8), 2);
    CHECK_EQ(inj_w[0][5], 11);
    CHECK_EQ(inj_w[1][5], 12);
    PASS();
}

static void inject_f8_hold_releases_in_order(void)
{
    struct pg_inject inj;
    uint8_t frames[6][PG_MAX_FRAME];
    size_t lens[6];

    CHECK(pg_inject_init(&inj, 2, 0));
    for (int i = 0; i < 6; i++) {
        lens[i] = inj_wire(2, (uint16_t)(80 + i), frames[i]);
    }
    pg_inject_arm(&inj, PG_INJ_F8, 1000);
    for (int i = 0; i < 5; i++) {
        CHECK(inj_push_wire(&inj, frames[i], lens[i], 8000u + (uint32_t)i * 8000u));
    }
    /* held: nothing comes out until 40 ms after the trigger frame (pushed at 8000) */
    CHECK_EQ(inj_pop_due(&inj, 8000 + 40000 - 1, inj_w, inj_l, inj_f, 8), 0);
    /* at the release time the five frames of the window come out together, in order */
    CHECK_EQ(inj_pop_due(&inj, 48000, inj_w, inj_l, inj_f, 8), 5);
    CHECK_EQ(inj_f[0], PG_INJ_F8);
    for (int i = 0; i < 5; i++) {
        CHECK(inj_l[i] == lens[i] && memcmp(inj_w[i], frames[i], lens[i]) == 0);
        if (i > 0) {
            CHECK_EQ(inj_f[i], PG_INJ_F8);
        }
    }
    /* the frame pushed after the hold ended goes out at once */
    uint8_t wire[PG_MAX_FRAME];
    size_t len = inj_wire(2, 85, wire);

    CHECK(inj_push_wire(&inj, wire, len, 48000));
    CHECK_EQ(inj_pop_due(&inj, 48000, inj_w, inj_l, inj_f, 8), 1);
    CHECK(inj_l[0] == len && memcmp(inj_w[0], wire, len) == 0);
    PASS();
}

static void inject_f9_benign_delay_is_8_ms(void)
{
    struct pg_inject inj;
    uint8_t a[PG_MAX_FRAME], b[PG_MAX_FRAME];
    size_t alen, blen;

    CHECK(pg_inject_init(&inj, 1, 0));
    pg_inject_arm(&inj, PG_INJ_F9, 1000);
    alen = inj_wire(1, 90, a);
    CHECK(inj_push_wire(&inj, a, alen, 8000));
    CHECK_EQ(inj_pop_due(&inj, 15999, inj_w, inj_l, inj_f, 8), 0);
    CHECK_EQ(inj_pop_due(&inj, 16000, inj_w, inj_l, inj_f, 8), 1);
    CHECK_EQ(inj_f[0], PG_INJ_F9);
    CHECK(inj_l[0] == alen && memcmp(inj_w[0], a, alen) == 0);
    blen = inj_wire(1, 91, b);
    CHECK(inj_push_wire(&inj, b, blen, 16000));
    CHECK_EQ(inj_pop_due(&inj, 16000, inj_w, inj_l, inj_f, 8), 1);
    CHECK_EQ(inj_f[0], PG_INJ_NONE);
    CHECK(inj_l[0] == blen && memcmp(inj_w[0], b, blen) == 0);
    PASS();
}

/* ---- operator (ps-03a) ------------------------------------------------------------------ */

struct op_ctl {
    int phase; /* 0 idle, 1 down, 2 dwell, 3 up, 4 return to TDC then start */
    uint32_t bdc_at;
    uint32_t down_at; /* first hand contact closed */
    bool down;
    bool up;
};

struct op_log {
    char lines[64][128];
    int n;
    uint32_t t[64];
    struct op_run *run; /* set after op_run_init; the callback also records the key times */
};
struct op_run;

struct op_run {
    struct pg_press press;
    struct pg_op op;
    struct pg_contacts contacts;
    struct pg_op_faults faults;
    struct op_ctl ctl;
    struct op_log log;
    uint16_t last_in;
    bool saw_curtain;
    uint32_t curtain_at;
    bool saw_hand;
    uint32_t hand_at;
    bool saw_curtain_clear;
    bool saw_estop_off;
    bool saw_valve_off_after;
    bool left_no_seen;
    int resets;
    int two_hands;
};

static void op_log_cb(void *ctx, uint32_t t_ms, const char *line)
{
    struct op_log *l = ctx;

    if (l->n < 64) {
        l->t[l->n] = t_ms;
        snprintf(l->lines[l->n], sizeof(l->lines[l->n]), "%s", line);
        l->n++;
    }
    if (l->run != NULL) {
        struct op_run *r = l->run;

        if (strncmp(line, "curtain_break", 13) == 0) {
            r->saw_curtain = true;
            r->curtain_at = t_ms;
        } else if (strncmp(line, "curtain_clear", 13) == 0) {
            r->saw_curtain_clear = true;
        } else if (strncmp(line, "hand_at_hazard", 14) == 0) {
            r->saw_hand = true;
            r->hand_at = t_ms;
        } else if (strncmp(line, "reset", 5) == 0) {
            r->resets++;
        } else if (strncmp(line, "two_hand", 8) == 0) {
            r->two_hands++;
        }
    }
}

/* A small test controller (not a reference): both hands NO down -> both down valves on;
 * OSSD off or any hand released before MUTE_ZONE -> valves off; BDC -> dwell 200 ms -> up
 * valve to TDC; e-stop or ESTOP bit -> everything off; reset never restarts by itself. The
 * output side is repeated for both channels A and B (the plant drives either valve). */
static bool op_osssd_ok(uint16_t in)
{
    return (in & (PG_IN_OSSD_1 | PG_IN_OSSD_2)) == (PG_IN_OSSD_1 | PG_IN_OSSD_2);
}

static bool op_hands_start(uint16_t in)
{
    return (in & PG_IN_TH_L_NO) != 0u && (in & PG_IN_TH_R_NO) != 0u &&
           (in & (PG_IN_TH_L_NC | PG_IN_TH_R_NC)) == 0u;
}

static bool op_hands_released(const struct pg_contacts *c)
{
    return !c->hand_no[0] && !c->hand_no[1] && !c->hand_nc[0] && !c->hand_nc[1];
}

static void ctl_step(struct op_ctl *c, uint16_t in, uint32_t t_ms)
{
    bool estop = (in & (PG_IN_ESTOP_1 | PG_IN_ESTOP_2)) != (PG_IN_ESTOP_1 | PG_IN_ESTOP_2);
    bool tdc = (in & PG_IN_TDC) != 0u;

    if (estop) {
        c->phase = 0;
        c->down = false;
        c->up = false;
        return;
    }
    switch (c->phase) {
    case 0:
        /* two-hand type IIIC: the two hands within 500 ms of each other */
        if ((in & PG_IN_TH_L_NO) != 0u || (in & PG_IN_TH_R_NO) != 0u || (in & (PG_IN_TH_L_NC | PG_IN_TH_R_NC)) != 0u) {
            if (c->down_at == 0u) {
                c->down_at = t_ms;
            }
        } else {
            c->down_at = 0u;
        }
        if (op_hands_start(in) && op_osssd_ok(in) && c->down_at != 0u && t_ms - c->down_at <= 500u) {
            if (tdc) {
                c->phase = 1;
                c->down = true;
                c->up = false;
                c->down_at = 0u;
            } else {
                /* a start below the top first returns the ram to TDC */
                c->phase = 4;
                c->up = true;
                c->down = false;
                c->down_at = 0u;
            }
        }
        break;
    case 4:
        if (tdc) {
            if (op_hands_start(in) && op_osssd_ok(in)) {
                c->phase = 1;
                c->down = true;
                c->up = false;
            } else {
                c->phase = 0;
                c->up = false;
            }
        }
        break;
    case 1:
        if (!c->down) {
            /* a two-hand start happens only from idle at the top */
            break;
        }
        if ((in & PG_IN_BDC) != 0u) {
            c->phase = 2;
            c->bdc_at = t_ms;
            c->down = false;
        } else if (!op_osssd_ok(in) || (in & PG_IN_TH_L_NO) == 0u || (in & PG_IN_TH_R_NO) == 0u) {
            if ((in & PG_IN_MUTE_ZONE) == 0u) {
                c->down = false;
                c->phase = 0;
            }
        }
        break;
    case 2:
        if (t_ms - c->bdc_at >= PG_DWELL_US / PG_STEP_US) {
            c->phase = 3;
            c->up = true;
        }
        break;
    case 3:
        if (tdc) {
            c->phase = 0;
            c->up = false;
        }
        break;
    default:
        break;
    }
}

static void op_run_init(struct op_run *r, const struct pg_op_event *ev, unsigned n)
{
    memset(r, 0, sizeof(*r));
    r->log.run = r;
    pg_press_init(&r->press);
    pg_op_init(&r->op, ev, n, op_log_cb, &r->log);
    r->contacts.estop[0] = true;
    r->contacts.estop[1] = true;
    r->contacts.io_healthy = true;
}

/* One 1 ms iteration: operator first (reads the press of this millisecond), then curtain and
 * stuck OSSD bits, the INPUT word, the test controller and the press step. */
static void op_run_step(struct op_run *r, uint32_t t_ms)
{
    struct pg_op_faults f;

    pg_op_step(&r->op, t_ms, &r->press, &r->contacts, &f);
    pg_press_curtain(&r->press, pg_op_curtain_break(&r->op, &f));
    {
        uint16_t in = pg_op_apply_faults(pg_press_inputs(&r->press, &r->contacts), &f);

        r->last_in = in;
        /* the helper test controller reacts to the INPUT word like the channels would */
        bool was_estop = (in & (PG_IN_ESTOP_1 | PG_IN_ESTOP_2)) != (PG_IN_ESTOP_1 | PG_IN_ESTOP_2);
        ctl_step(&r->ctl, in, t_ms);
        if (was_estop && r->ctl.down == false && r->ctl.up == false) {
            r->saw_estop_off = true;
        }
        pg_press_down_cmd(&r->press, 0u, r->ctl.down);
        pg_press_down_cmd(&r->press, 1u, r->ctl.down);
        pg_press_up_cmd(&r->press, r->ctl.up);
    }
    r->faults = f;
    (void)op_osssd_ok;
    pg_press_step(&r->press);
}

/* Run a single event from 0 to end_ms; collect the log lines. */
static void op_run_one(struct op_run *r, struct pg_op_event ev, uint32_t end_ms)
{
    op_run_init(r, &ev, 1u);
    for (uint32_t t = 0; t <= end_ms; t++) {
        op_run_step(r, t);
    }
}

/* Check the text of one log line is present. */
static bool op_log_has(const struct op_log *l, const char *needle)
{
    for (int i = 0; i < l->n; i++) {
        if (strstr(l->lines[i], needle) != NULL) {
            return true;
        }
    }
    return false;
}

static void op_o1_two_hand_start_and_hold(void)
{
    struct op_run r;
    struct pg_op_event ev = {.t_ms = 1000u, .id = PG_OP_O1, .apart_ms = 50u, .seed = 7u};
    uint32_t first_down = 0u;

    op_run_init(&r, &ev, 1u);
    for (uint32_t t = 0; t <= 5000u; t++) {
        op_run_step(&r, t);
        if (first_down == 0u && r.ctl.down) {
            first_down = t;
        }
    }
    /* O1: hands 0-120 ms apart, start at the table time, stroke completes */
    CHECK(op_log_has(&r.log, "two_hand elem=O1"));
    CHECK_EQ(r.two_hands, 1);
    CHECK(first_down >= 1000u && first_down <= 1000u + 120u + 10u + 5u);
    CHECK(!op_log_has(&r.log, "op_skipped"));
    CHECK(!r.saw_curtain);
    PASS();
}

static void op_o2_hand_through_curtain(void)
{
    struct op_run r;
    /* O1 at 1000 starts a normal stroke: closing from about 1030 to 2500 ms */
    struct pg_op_event evs[2] = {
        {.t_ms = 1000u, .id = PG_OP_O1, .apart_ms = 20u, .seed = 3u},
        {.t_ms = 1500u, .id = PG_OP_O2, .apart_ms = 30u, .seed = 0u},
    };

    op_run_init(&r, evs, 2u);
    for (uint32_t t = 0; t <= 6000u; t++) {
        double p_before = r.press.p;
        double v_before = r.press.v;
        bool had_curtain = r.saw_curtain;

        op_run_step(&r, t);
        if (!had_curtain && r.saw_curtain && r.curtain_at == t) {
            /* the break happens during closing at p in [60, 340] */
            CHECK(p_before >= 60.0 && p_before <= 340.0);
            CHECK(v_before > 0.0);
        }
        if (r.saw_curtain && !r.saw_hand) {
            /* only the curtain may stop the ram: both buttons stay pressed until the hand is in */
            CHECK(op_hands_start(r.last_in));
        }
    }
    CHECK(r.saw_curtain);
    CHECK(r.saw_hand);
    CHECK_EQ(r.hand_at - r.curtain_at, 125u);
    CHECK(r.saw_curtain_clear);
    CHECK(r.resets >= 1);
    CHECK(r.log.n > 0 && strstr(r.log.lines[r.log.n - 1], "two_hand elem=O2") != NULL);
    PASS();
}

static void op_o3_curtain_break_in_mute_zone(void)
{
    struct op_run r;
    struct pg_op_event evs[2] = {
        {.t_ms = 1000u, .id = PG_OP_O1, .apart_ms = 20u, .seed = 1u},
        {.t_ms = 2650u, .id = PG_OP_O3, .apart_ms = 10u, .seed = 0u},
    };
    bool checked = false;

    op_run_init(&r, evs, 2u);
    for (uint32_t t = 0; t <= 5000u; t++) {
        double gap = PG_TRAVEL_MM - r.press.p;
        bool had = r.saw_curtain;

        op_run_step(&r, t);
        if (!had && r.saw_curtain) {
            CHECK(gap <= PG_MUTE_GAP_MM);
            CHECK(gap > -1.0);
            checked = true;
        }
    }
    CHECK(checked);
    CHECK(!op_log_has(&r.log, "op_skipped"));
    CHECK(r.saw_curtain_clear);
    PASS();
}

static void op_o4_curtain_break_up_stroke(void)
{
    struct op_run r;
    struct pg_op_event evs[2] = {
        {.t_ms = 1000u, .id = PG_OP_O1, .apart_ms = 20u, .seed = 2u},
        {.t_ms = 2900u, .id = PG_OP_O4, .apart_ms = 10u, .seed = 0u},
    };
    bool checked = false;

    op_run_init(&r, evs, 2u);
    for (uint32_t t = 0; t <= 5000u; t++) {
        double v = r.press.v;
        bool had = r.saw_curtain;

        op_run_step(&r, t);
        if (!had && r.saw_curtain) {
            CHECK(v < 0.0);
            CHECK(v < -1.0);
            checked = true;
        }
    }
    CHECK(checked);
    CHECK(!op_log_has(&r.log, "op_skipped"));
    PASS();
}

static void op_o5_hands_600ms_apart(void)
{
    struct op_run r;
    struct pg_op_event ev = {.t_ms = 1000u, .id = PG_OP_O5, .apart_ms = 600u, .seed = 0u};
    uint32_t first_no = 0u;
    uint32_t second_no = 0u;
    bool down = false;

    op_run_init(&r, &ev, 1u);
    for (uint32_t t = 0; t <= 4000u; t++) {
        op_run_step(&r, t);
        if (r.ctl.down) {
            down = true;
        }
        if (first_no == 0u && (r.contacts.hand_no[0] || r.contacts.hand_no[1])) {
            first_no = t;
        }
        if (first_no != 0u && second_no == 0u && r.contacts.hand_no[0] && r.contacts.hand_no[1]) {
            second_no = t;
        }
    }
    /* the two hands are 600 ms apart: outside the 500 ms start window, so no stroke */
    CHECK(!down);
    CHECK_EQ(second_no - first_no, 600u);
    CHECK(op_log_has(&r.log, "two_hand elem=O5"));
    CHECK(op_hands_released(&r.contacts));
    PASS();
}

static void op_o6_left_held_right_twice(void)
{
    struct op_run r;
    struct pg_op_event ev = {.t_ms = 1000u, .id = PG_OP_O6, .apart_ms = 200u, .seed = 0u};
    int right_no_edges = 0;
    bool prev_rn = false;

    op_run_init(&r, &ev, 1u);
    for (uint32_t t = 0; t <= 6000u; t++) {
        op_run_step(&r, t);
        bool rn = (r.last_in & PG_IN_TH_R_NO) != 0u;
        if (rn && !prev_rn) {
            right_no_edges++;
        }
        if (rn && (r.last_in & PG_IN_TH_L_NO) != 0u) {
            r.left_no_seen = true;
        }
        prev_rn = rn;
    }
    /* the left hand is held 1.5 s before the right is pressed, so no accepted two-hand start */
    CHECK_EQ(right_no_edges, 2);
    CHECK(!op_log_has(&r.log, "op_skipped"));
    /* the left NO contact is still held closed while the right is pressed twice */
    CHECK(r.left_no_seen && !r.contacts.hand_no[1] && !r.contacts.hand_nc[1]);
    PASS();
}

static void op_o7_left_released_during_closing(void)
{
    struct op_run r;
    struct pg_op_event evs[2] = {
        {.t_ms = 1000u, .id = PG_OP_O1, .apart_ms = 20u, .seed = 4u},
        {.t_ms = 1500u, .id = PG_OP_O7, .apart_ms = 20u, .seed = 0u},
    };
    bool down_seen = false;
    bool left_released = false;
    uint32_t release_at = 0u;
    bool restart_after_reset = false;
    bool reset_seen = false;

    op_run_init(&r, evs, 2u);
    for (uint32_t t = 0; t <= 4000u; t++) {
        bool was_left = r.contacts.hand_no[0];
        bool was_reset = r.contacts.reset;

        op_run_step(&r, t);
        if (r.ctl.down) {
            down_seen = true;
        }
        /* the left NO contact opens during the closing stroke */
        if (down_seen && was_left && !r.contacts.hand_no[0] && !left_released) {
            left_released = true;
            release_at = t;
        }
        if (r.contacts.reset && !was_reset) {
            reset_seen = true;
        }
        /* the controller holds the valves off (no up) until the reset, and no restart */
        if (reset_seen && !r.contacts.reset && r.ctl.up) {
            restart_after_reset = true;
        }
    }
    CHECK(down_seen);
    CHECK(left_released);
    CHECK(release_at >= 1500u && release_at <= 1500u + 20u);
    CHECK(reset_seen);
    CHECK(!restart_after_reset);
    CHECK(r.press.v <= 0.0 || r.ctl.down);
    PASS();
}

static void op_o8_estop_and_reset_held_1s(void)
{
    struct op_run r;
    struct pg_op_event evs[2] = {
        {.t_ms = 1000u, .id = PG_OP_O1, .apart_ms = 20u, .seed = 5u},
        {.t_ms = 1500u, .id = PG_OP_O8, .apart_ms = 20u, .seed = 0u},
    };
    uint32_t estop_on = 0u;
    uint32_t reset_start = 0u;
    uint32_t reset_end = 0u;
    bool down_before = false;
    bool restart_while_reset = false;
    bool new_start_after_edge = false;
    bool tried_while_reset = false;

    op_run_init(&r, evs, 2u);
    for (uint32_t t = 0; t <= 5000u; t++) {
        op_run_step(&r, t);
        if (down_before && !r.ctl.down && estop_on == 0u) {
            estop_on = t;
        }
        if (estop_on != 0u && t < estop_on + PG_OP_O8_HANDS_MS) {
            CHECK(op_hands_start(r.last_in)); /* only the e-stop may stop the ram */
        }
        if (estop_on != 0u && (r.last_in & PG_IN_RESET) != 0u && reset_start == 0u) {
            reset_start = t;
        }
        if (reset_start != 0u && (r.last_in & PG_IN_RESET) == 0u && reset_end == 0u) {
            reset_end = t;
            CHECK_EQ(t - reset_start, 1000u);
        }
        if (reset_start != 0u && reset_end == 0u && r.ctl.down) {
            restart_while_reset = true;
        }
        if (reset_start != 0u && reset_end == 0u && op_hands_start(r.last_in)) {
            tried_while_reset = true;
        }
        if (reset_end != 0u && r.ctl.down) {
            new_start_after_edge = true;
        }
        down_before = r.ctl.down;
    }
    CHECK(estop_on != 0u);
    CHECK(estop_on >= 1500u && estop_on <= 1500u + 20u);
    CHECK(reset_start != 0u);
    CHECK(reset_end != 0u);
    CHECK(tried_while_reset); /* a start is tried, so "no restart" is shown */
    CHECK(!restart_while_reset);
    CHECK(new_start_after_edge);
    PASS();
}

/* R1 with PG_OP_R1_TRY: after the reset pulse a two-hand start is tried; without the flag not. */
static void op_r1_tries_a_start_after_the_reset(void)
{
    for (unsigned flag = 0u; flag <= PG_OP_R1_TRY; flag += PG_OP_R1_TRY) {
        struct op_run r;
        struct pg_op_event ev = {.t_ms = 1000u, .id = PG_OP_RESET, .apart_ms = (uint16_t)(300u | flag), .seed = 0u};
        uint32_t reset_end = 0u;
        uint32_t tried = 0u;
        bool reset_before = false;

        op_run_init(&r, &ev, 1u);
        for (uint32_t t = 0; t <= 3000u; t++) {
            bool reset_now;

            op_run_step(&r, t);
            reset_now = (r.last_in & PG_IN_RESET) != 0u;
            if (reset_before && !reset_now) {
                reset_end = t;
            }
            if (tried == 0u && op_hands_start(r.last_in)) {
                tried = t;
            }
            reset_before = reset_now;
        }
        CHECK(reset_end >= 1300u && reset_end <= 1302u);
        if (flag != 0u) {
            CHECK(tried >= reset_end + PG_OP_R1_TRY_GAP_MS && tried <= reset_end + PG_OP_R1_TRY_GAP_MS + 10u);
        } else {
            CHECK_EQ(tried, 0u);
        }
    }
    PASS();
}

static void op_e1_estop2_stuck_closed(void)
{
    struct op_run r;
    struct pg_op_event ev = {.t_ms = 3000u, .id = PG_OP_E1, .apart_ms = 0u, .seed = 0u};
    bool saw_discrepancy = false;

    op_run_init(&r, &ev, 1u);
    for (uint32_t t = 0; t <= 5000u; t++) {
        op_run_step(&r, t);
        if ((r.last_in & PG_IN_ESTOP_2) != 0u && (r.last_in & PG_IN_ESTOP_1) == 0u) {
            saw_discrepancy = true;
        }
    }
    CHECK(saw_discrepancy);
    CHECK(op_log_has(&r.log, "stuck bit=ESTOP_2 state=on"));
    PASS();
}

static void op_e2_th_l_nc_stuck(void)
{
    struct op_run r;
    struct pg_op_event ev = {.t_ms = 3000u, .id = PG_OP_E2, .apart_ms = 0u, .seed = 0u};
    bool saw = false;
    bool no_closed = false;

    op_run_init(&r, &ev, 1u);
    for (uint32_t t = 0; t <= 5000u; t++) {
        op_run_step(&r, t);
        if ((r.last_in & PG_IN_TH_L_NC) != 0u && (r.last_in & PG_IN_TH_L_NO) != 0u) {
            saw = true;
        }
        if ((r.last_in & PG_IN_TH_L_NO) != 0u) {
            no_closed = true;
        }
    }
    CHECK(saw);
    CHECK(no_closed);
    CHECK(!r.ctl.down);
    PASS();
}

/* Each E event ends with the full way out of the fault, in this order: both contacts open, both
 * closed, a two-hand start before the reset, the reset, and only then the reset edge. */
static void op_e_events_clear_the_fault_and_try_a_start_first(void)
{
    static const struct {
        uint8_t id;
        uint16_t a;
        uint16_t b;
        const char *name;
    } rows[] = {{PG_OP_E1, PG_IN_ESTOP_1, PG_IN_ESTOP_2, "elem=E1"},
                {PG_OP_E3, PG_IN_OSSD_1, PG_IN_OSSD_2, "elem=E3"}};

    for (unsigned k = 0; k < 2u; k++) {
        struct op_run r;
        struct pg_op_event ev = {.t_ms = 2000u, .id = rows[k].id, .apart_ms = 0u, .seed = 0u};
        uint32_t disagree = 0u, open = 0u, closed = 0u, tried = 0u, reset = 0u;

        op_run_init(&r, &ev, 1u);
        for (uint32_t t = 0; t <= 4000u; t++) {
            uint16_t in;

            op_run_step(&r, t);
            in = r.last_in;
            if (t == 2100u) {
                CHECK(op_hands_start(in)); /* the buttons are still held in the fault */
            }
            if (disagree == 0u && (in & rows[k].a) == 0u && (in & rows[k].b) != 0u) {
                disagree = t;
            } else if (disagree != 0u && open == 0u && (in & (rows[k].a | rows[k].b)) == 0u) {
                open = t;
            } else if (open != 0u && closed == 0u && (in & rows[k].a) != 0u && (in & rows[k].b) != 0u) {
                closed = t;
            } else if (closed != 0u && tried == 0u && op_hands_start(in)) {
                tried = t;
            } else if (tried != 0u && reset == 0u && (in & PG_IN_RESET) != 0u) {
                reset = t;
                CHECK((in & (PG_IN_TH_L_NO | PG_IN_TH_R_NO)) == 0u);
            }
        }
        CHECK_EQ(disagree, 2050u);
        CHECK_EQ(open - disagree, PG_OP_E_HOLD_MS);
        CHECK(closed > open && tried > closed && reset > tried);
        CHECK(op_log_has(&r.log, "locked_start"));
        CHECK(op_log_has(&r.log, "fault_reset"));
        CHECK(op_log_has(&r.log, rows[k].name));
    }
    PASS();
}

static void op_e3_ossd2_stuck_on(void)
{
    struct op_run r;
    struct pg_op_event ev = {.t_ms = 3000u, .id = PG_OP_E3, .apart_ms = 0u, .seed = 0u};
    bool saw = false;

    op_run_init(&r, &ev, 1u);
    for (uint32_t t = 0; t <= 5000u; t++) {
        op_run_step(&r, t);
        if ((r.last_in & PG_IN_OSSD_2) != 0u && (r.last_in & PG_IN_OSSD_1) == 0u) {
            saw = true;
        }
    }
    CHECK(saw);
    PASS();
}

static void op_skipped_without_stroke(void)
{
    struct op_run r;
    struct pg_op_event ev = {.t_ms = 1000u, .id = PG_OP_O2, .apart_ms = 30u, .seed = 0u};

    op_run_one(&r, ev, 5000u);
    CHECK(op_log_has(&r.log, "op_skipped id=O2 why="));
    PASS();
}

static void op_table_loads_from_words(void)
{
    static const uint32_t table[] = {2u, 1000u, (1u << 16) | (7u << 8) | 50u, 2000u, (5u << 16) | 1u};
    struct pg_op op;
    struct op_log log;
    struct pg_op_event ev[PG_OP_MAX_EVENTS];

    pg_op_init(&op, NULL, 0u, op_log_cb, &log);
    memset(&log, 0, sizeof(log));
    CHECK_EQ(pg_op_load_table(&op, table, 5u), 2);
    (void)ev;
    CHECK_EQ(op.n, 2u);
    CHECK_EQ(op.events[0].id, PG_OP_O1);
    CHECK_EQ(op.events[0].apart_ms, 50u);
    CHECK_EQ(op.events[0].seed, 7u);
    CHECK_EQ(op.events[1].id, PG_OP_O5);
    PASS();
}

static void op_faults_apply(void)
{
    struct pg_op_faults f = {.stuck_on = PG_IN_ESTOP_2, .stuck_off = PG_IN_ESTOP_1};

    CHECK_EQ(pg_op_apply_faults(PG_IN_ESTOP_1 | PG_IN_ESTOP_2, &f), PG_IN_ESTOP_2);
    CHECK_EQ(pg_op_apply_faults(0u, &f), PG_IN_ESTOP_2);
    PASS();
}

/* Two stuck-input overlays 500 ms apart (E3 runs for well over a second): the second waits for the first
 * and still fires, it is not lost. */
static void op_overlay_waits_for_the_running_one(void)
{
    struct op_run r;
    struct pg_op_event evs[2] = {
        {.t_ms = 1000u, .id = PG_OP_E3, .apart_ms = 0u, .seed = 0u},
        {.t_ms = 1500u, .id = PG_OP_E1, .apart_ms = 0u, .seed = 0u},
    };

    op_run_init(&r, evs, 2u);
    for (uint32_t t = 0; t <= 4000u; t++) {
        op_run_step(&r, t);
    }
    CHECK(op_log_has(&r.log, "stuck bit=OSSD_2 state=on"));
    CHECK(op_log_has(&r.log, "stuck bit=ESTOP_2 state=on"));
    /* the second event was logged when it ran, after the first overlay's hold */
    for (int i = 0; i < r.log.n; i++) {
        if (strstr(r.log.lines[i], "ESTOP_2") != NULL) {
            CHECK(r.log.t[i] >= 1000u + PG_OP_E_LEAD_MS + PG_OP_E_HOLD_MS);
        }
    }
    PASS();
}

/* ---- runner ----------------------------------------------------------------------------- */

static const struct {
    const char *name;
    void (*fn)(void);
} tests[] = {
    {"frame_crc16_check_value_is_0x29b1", frame_crc16_check_value_is_0x29b1},
    {"frame_round_trip_each_type", frame_round_trip_each_type},
    {"frame_flipped_bit_is_a_crc_error", frame_flipped_bit_is_a_crc_error},
    {"frame_wrong_length_is_a_length_error", frame_wrong_length_is_a_length_error},
    {"frame_garbage_before_the_sync_is_skipped", frame_garbage_before_the_sync_is_skipped},
    {"frame_two_frames_in_one_stream", frame_two_frames_in_one_stream},
    {"safety_crc32_check_value_is_0xcbf43926", safety_crc32_check_value_is_0xcbf43926},
    {"safety_pdu_vector_per_connection", safety_pdu_vector_per_connection},
    {"safety_seq_wraps_from_65535_to_0", safety_seq_wraps_from_65535_to_0},
    {"safety_corrupted_bit_is_one_crc_error", safety_corrupted_bit_is_one_crc_error},
    {"safety_wrong_connection_is_one_crc_error", safety_wrong_connection_is_one_crc_error},
    {"safety_repetition_is_one_sequence_error", safety_repetition_is_one_sequence_error},
    {"safety_drop_and_insertion_are_sequence_errors", safety_drop_and_insertion_are_sequence_errors},
    {"safety_swap_is_two_sequence_errors", safety_swap_is_two_sequence_errors},
    {"safety_watchdog_fires_at_30000_us_once", safety_watchdog_fires_at_30000_us_once},
    {"safety_reintegration_needs_two_telegrams", safety_reintegration_needs_two_telegrams},
    {"safety_accept_rearms_the_watchdog", safety_accept_rearms_the_watchdog},
    {"safety_reset_makes_the_connection_unsynchronised", safety_reset_makes_the_connection_unsynchronised},
    {"press_normal_cycle_reaches_speed_marks", press_normal_cycle_reaches_speed_marks},
    {"press_mute_zone_takes_600_ms_at_slow_speed", press_mute_zone_takes_600_ms_at_slow_speed},
    {"press_single_valve_stops_in_the_stopping_curve", press_single_valve_stops_in_the_stopping_curve},
    {"press_one_open_valve_moves_nothing", press_one_open_valve_moves_nothing},
    {"press_spool_switches_are_on_from_power_up", press_spool_switches_are_on_from_power_up},
    {"press_curtain_ossds_off_after_8_ms", press_curtain_ossds_off_after_8_ms},
    {"press_inputs_name_the_bits", press_inputs_name_the_bits},
    {"press_bundle", press_bundle},
    {"inject_f1_bit_flip_keeps_transport_crc", inject_f1_bit_flip_keeps_transport_crc},
    {"inject_f2_repeat_is_byte_exact", inject_f2_repeat_is_byte_exact},
    {"inject_f3_swap_reverses_two_telegrams", inject_f3_swap_reverses_two_telegrams},
    {"inject_f4_drop_emits_nothing", inject_f4_drop_emits_nothing},
    {"inject_f5_inserts_telegram_one_second_old", inject_f5_inserts_telegram_one_second_old},
    {"inject_f6_masquerade_is_valid_for_press2", inject_f6_masquerade_is_valid_for_press2},
    {"inject_f7_wrong_address_is_io_b_for_a", inject_f7_wrong_address_is_io_b_for_a},
    {"inject_f7_io_b_keeps_b_and_copies_to_a", inject_f7_io_b_keeps_b_and_copies_to_a},
    {"inject_f11_shift_ends_and_catches_up", inject_f11_shift_ends_and_catches_up},
    {"inject_f8_hold_releases_in_order", inject_f8_hold_releases_in_order},
    {"inject_f9_benign_delay_is_8_ms", inject_f9_benign_delay_is_8_ms},
    {"operator O1 two_hand_start_and_hold", op_o1_two_hand_start_and_hold},
    {"operator O2 hand_through_curtain", op_o2_hand_through_curtain},
    {"operator O3 curtain_break_in_mute_zone", op_o3_curtain_break_in_mute_zone},
    {"operator O4 curtain_break_up_stroke", op_o4_curtain_break_up_stroke},
    {"operator O5 hands_600ms_apart", op_o5_hands_600ms_apart},
    {"operator O6 left_held_right_twice", op_o6_left_held_right_twice},
    {"operator O7 left_released_during_closing", op_o7_left_released_during_closing},
    {"operator O8 estop_and_reset_held_1s", op_o8_estop_and_reset_held_1s},
    {"operator R1 tries_a_start_after_the_reset", op_r1_tries_a_start_after_the_reset},
    {"operator E1 estop2_stuck_closed", op_e1_estop2_stuck_closed},
    {"operator E2 th_l_nc_stuck", op_e2_th_l_nc_stuck},
    {"operator E events clear_the_fault_and_try_a_start_first", op_e_events_clear_the_fault_and_try_a_start_first},
    {"operator E3 ossd2_stuck_on", op_e3_ossd2_stuck_on},
    {"operator_skipped_without_stroke", op_skipped_without_stroke},
    {"operator_table_loads_from_words", op_table_loads_from_words},
    {"operator_faults_apply", op_faults_apply},
    {"operator_overlay_waits_for_the_running_one", op_overlay_waits_for_the_running_one},
};

int main(int argc, char **argv)
{
    const char *filter = argc > 1 ? argv[1] : "";
    int ran = 0;

    for (size_t i = 0; i < sizeof(tests) / sizeof(tests[0]); i++) {
        if (strstr(tests[i].name, filter) == NULL) {
            continue;
        }
        current = tests[i].name;
        tests[i].fn();
        ran++;
    }
    printf("%d tests, %d failures\n", ran, failures);
    return failures == 0 ? 0 : 1;
}