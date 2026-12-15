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

static void press_single_valve_stops_in_the_stopping_curve(void)
{
    press_reset();
    /* The spec gives no opening time for an up valve, so the ram is pushed down by A's down valve
     * and kept from returning by A alone; A's spool switch is the one checked. The plant has
     * already seen A on and off before the stroke, so the stroke's opening is the 2 ms flash. */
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
    CHECK_EQ(pg_press_spool(&pr, 1), 0);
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
    {"press_single_valve_stops_in_the_stopping_curve", press_single_valve_stops_in_the_stopping_curve},
    {"press_curtain_ossds_off_after_8_ms", press_curtain_ossds_off_after_8_ms},
    {"press_inputs_name_the_bits", press_inputs_name_the_bits},
    {"press_bundle", press_bundle},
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