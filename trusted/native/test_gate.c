/* PressGuard native test gate (spec section 6, TODOs 1-8).
 *
 * Pure C, a fake clock, gcc host build: prints PASS/FAIL per check and exits 0 only when all
 * checks pass. Part 1 (codec, supervision, inputs, two-hand) and part 2 in test_gate_ext.c
 * (stroke, valve monitor, cross-monitor, scan, HMI status).
 */
#include <stdarg.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include "inputs.h"
#include "pg_codec.h"
#include "pressguard.h"
#include "rpc.h"
#include "supervision.h"
#include "twohand.h"

static int g_fail;
static int g_pass;

/* ps-11: every native failure prints the assertion expression and source line, plus any
 * caller-supplied values compared (gate_check_exv). */
void gate_check_exv(const char *name, bool ok, const char *expr, const char *file, int line,
                    const char *fmt, ...)
{
    const char *broken = pg_rpc_broken();
    if (ok && broken == NULL) {
        g_pass++;
        printf("PASS %s\n", name);
        return;
    }
    g_fail++;
    if (broken != NULL) {
        printf("FAIL %s: %s\n", name, broken);
        return;
    }
    printf("FAIL %s file=%s:%d expr=%s", name, file, line, expr);
    if (fmt != NULL && fmt[0] != '\0') {
        va_list ap;
        printf(" values=");
        va_start(ap, fmt);
        vprintf(fmt, ap);
        va_end(ap);
    }
    printf("\n");
}

void gate_check_ex(const char *name, bool ok, const char *expr, const char *file, int line)
{
    gate_check_exv(name, ok, expr, file, line, NULL);
}

#define check(name, expr) gate_check_ex((name), (expr), #expr, __FILE__, __LINE__)
#define checkv(name, expr, fmt, ...) \
    gate_check_exv((name), (expr), #expr, __FILE__, __LINE__, fmt, ##__VA_ARGS__)

static void test_crc(void)
{
    const uint8_t s[] = "123456789";
    /* The CRC-32 check value of "123456789" is 0xCBF43926; pg_crc32_conn folds the id ahead
     * of the data, so even id 0 gives another value (0x22896B0A, as pg_ref.py). */
    check("crc32 check value CBF43926", pg_crc32(s, 9u) == 0xCBF43926u);
    check("crc32 with connection id 0 is 0x22896B0A", pg_crc32_conn(0u, s, 9u) == 0x22896B0Au);
    check("crc32 connection id changes the value",
          pg_crc32_conn(0u, s, 9u) != pg_crc32_conn(1u, s, 9u));
    check("crc16 check value 0x29B1 for 123456789", pg_crc16(s, 9u) == 0x29B1u);
    check("crc32 data coverage changes the value",
          pg_crc32_conn(0u, s, 8u) != pg_crc32_conn(0u, s, 9u));
    check("crc32 connection id 0x51A00001 differs from its data alone",
          pg_crc32_conn(PG_CONN_IO_A, s, 9u) != pg_crc32_conn(0u, s, 9u));
    check("crc32 connection id 0x51A00002 differs from 0x51A00001",
          pg_crc32_conn(PG_CONN_IO_B, s, 9u) != pg_crc32_conn(PG_CONN_IO_A, s, 9u));
}

static void test_pdu_vectors(void)
{
    struct pg_input in = {1u, 0x2A5Fu, 0x01u};
    uint8_t buf[PG_XSTATE_LEN];
    struct pg_input got;
    struct pg_output go;
    struct pg_xstate gx;

    pg_input_build(&in, PG_CONN_IO_A, buf);
    check("input head little-endian 0100 5f2a 01",
          buf[0] == 0x01u && buf[1] == 0x00u && buf[2] == 0x5Fu && buf[3] == 0x2Au &&
              buf[4] == 0x01u);
    check("input vector CRC round-trip connection A",
          pg_input_check(buf, PG_INPUT_LEN, PG_CONN_IO_A, &got) && got.seq == 1u &&
              got.inputs == 0x2A5Fu && got.io_status == 0x01u);
    check("input vector rejected on connection B",
          !pg_input_check(buf, PG_INPUT_LEN, PG_CONN_IO_B, &got));
    uint8_t buf2[PG_XSTATE_LEN];

    pg_input_build(&in, PG_CONN_IO_B, buf2);
    check("input vector connection B differs only in CRC",
          memcmp(buf, buf2, 5u) == 0 && memcmp(&buf[5], &buf2[5], 4u) != 0);
    check("input vector connection B accepted on B",
          pg_input_check(buf2, PG_INPUT_LEN, PG_CONN_IO_B, &got));

    struct pg_output out = {1u, 0x01u, PG_ST_CLOSING};

    pg_output_build(&out, PG_CONN_A_IO, buf);
    check("output vector round-trip A->IO",
          pg_output_check(buf, PG_OUTPUT_LEN, PG_CONN_A_IO, &go) && go.outputs == 0x01u &&
              go.ch_status == PG_ST_CLOSING && go.seq == 1u);
    check("output vector rejected on connection B->IO and A->B",
          !pg_output_check(buf, PG_OUTPUT_LEN, PG_CONN_B_IO, &go) &&
              !pg_output_check(buf, PG_OUTPUT_LEN, PG_CONN_A_B, &go));
    pg_output_build(&out, PG_CONN_B_IO, buf);
    check("output vector round-trip B->IO",
          pg_output_check(buf, PG_OUTPUT_LEN, PG_CONN_B_IO, &go) &&
              !pg_output_check(buf, PG_OUTPUT_LEN, PG_CONN_A_IO, &go));

    struct pg_xstate xs = {7u, 0x2A5Fu, PG_ST_CLOSING, 0x01u, PG_FAULT_COMM};

    pg_xstate_build(&xs, PG_CONN_A_B, buf);
    check("xstate vector round-trip A->B",
          pg_xstate_check(buf, PG_XSTATE_LEN, PG_CONN_A_B, &gx) && gx.seq == 7u &&
              gx.inputs == 0x2A5Fu && gx.state == PG_ST_CLOSING &&
              gx.faults == PG_FAULT_COMM);
    check("xstate vector rejected on connection B->A",
          !pg_xstate_check(buf, PG_XSTATE_LEN, PG_CONN_B_A, &gx));
    pg_xstate_build(&xs, PG_CONN_B_A, buf);
    check("xstate vector round-trip B->A",
          pg_xstate_check(buf, PG_XSTATE_LEN, PG_CONN_B_A, &gx) &&
              !pg_xstate_check(buf, PG_XSTATE_LEN, PG_CONN_A_B, &gx));

    static const uint32_t conns[6] = {PG_CONN_IO_A, PG_CONN_IO_B, PG_CONN_A_IO,
                                      PG_CONN_B_IO, PG_CONN_A_B, PG_CONN_B_A};
    uint32_t crcs[6];
    bool distinct = true;

    for (unsigned i = 0; i < 6u; i++) {
        crcs[i] = pg_crc32_conn(conns[i], buf, PG_XSTATE_LEN - 4u);
        for (unsigned j = 0; j < i; j++) {
            if (crcs[j] == crcs[i]) {
                distinct = false;
            }
        }
    }
    check("six connection ids give six distinct PDUs", distinct);

    struct pg_status st = {PG_ST_IDLE, 0x0001u, PG_ERR_CRC, 0x0102u, 0x0007u};

    pg_status_build(&st, buf);
    struct pg_status gs;

    check("status round-trip has no CRC-32 check",
          pg_status_check(buf, PG_STATUS_LEN, &gs) && gs.state == PG_ST_IDLE &&
              gs.faults == 0x0001u && gs.last_comm_error == PG_ERR_CRC &&
              gs.comm_error_count == 0x0102u && gs.strokes == 0x0007u &&
              !pg_status_check(buf, PG_STATUS_LEN - 1u, &gs));
}

static void test_frame(void)
{
    uint8_t pdu[PG_OUTPUT_LEN];
    uint8_t frame[PG_MAX_FRAME];
    struct pg_output out = {1u, 0x01u, PG_ST_IDLE};

    pg_output_build(&out, PG_CONN_A_IO, pdu);
    size_t n = pg_frame_build(PG_ADDR_IO, PG_ADDR_A, PG_TYPE_OUTPUT, pdu, PG_OUTPUT_LEN, frame);
    const size_t last = n >= 2u ? n - 2u : 0u; /* the length is the participant's */

    check("frame length 7 + payload", n == PG_OUTPUT_LEN + PG_OVERHEAD);
    check("frame sync 0x7E", frame[0] == PG_SYNC);
    struct pg_rx_frame rf;

    check("frame parse round-trip",
          pg_frame_parse(frame, n, &rf) && rf.dst == PG_ADDR_IO && rf.src == PG_ADDR_A &&
              rf.type == PG_TYPE_OUTPUT && rf.len == PG_OUTPUT_LEN &&
              memcmp(rf.payload, pdu, PG_OUTPUT_LEN) == 0);
    check("frame CRC high byte first",
          frame[last] == (uint8_t)(pg_crc16(&frame[1], PG_OUTPUT_LEN + 4u) >> 8));
    frame[2] ^= 0x01u;
    check("frame bad CRC-16 rejected", !pg_frame_parse(frame, n, &rf));
    frame[2] ^= 0x01u;
    check("frame wrong length rejected", !pg_frame_parse(frame, last + 1u, &rf));
    const uint8_t big[PG_MAX_PAYLOAD + 1u] = {0};
    check("frame oversized payload refused",
          pg_frame_build(PG_ADDR_IO, PG_ADDR_A, PG_TYPE_OUTPUT, big, sizeof big,
                         frame) == 0);
}

static void test_classify(void)
{
    uint8_t pdu[PG_OUTPUT_LEN];
    struct pg_output out = {0u, 0x00u, PG_ST_IDLE};
    bool synced = false;
    uint16_t expect = 0;

    pg_output_build(&out, PG_CONN_A_IO, pdu);
    check("classify first good telegram valid",
          pg_classify(pdu, PG_OUTPUT_LEN, PG_CONN_A_IO, &synced, &expect) == PG_CLASS_OK &&
              synced && expect == 1u);
    check("classify wrong connection is crc",
          pg_classify(pdu, PG_OUTPUT_LEN, PG_CONN_B_IO, &synced, &expect) == PG_CLASS_CRC &&
              !synced);
    synced = true;
    expect = 1u;
    check("classify wrong seq is sequence",
          pg_classify(pdu, PG_OUTPUT_LEN, PG_CONN_A_IO, &synced, &expect) ==
                  PG_CLASS_SEQUENCE &&
              !synced);
    out.seq = 65535u;
    pg_output_build(&out, PG_CONN_A_IO, pdu);
    synced = true;
    expect = 65535u;
    check("classify seq 65535 accepted",
          pg_classify(pdu, PG_OUTPUT_LEN, PG_CONN_A_IO, &synced, &expect) == PG_CLASS_OK &&
              expect == 0u);
    out.seq = 0u;
    pg_output_build(&out, PG_CONN_A_IO, pdu);
    check("classify wrap 65535 -> 0 accepted",
          pg_classify(pdu, PG_OUTPUT_LEN, PG_CONN_A_IO, &synced, &expect) == PG_CLASS_OK &&
              expect == 1u);
    pdu[0] ^= 0x01u;
    check("classify corrupted payload is crc",
          pg_classify(pdu, PG_OUTPUT_LEN, PG_CONN_A_IO, &synced, &expect) == PG_CLASS_CRC &&
              !synced);
    check("classify bad length is crc",
          pg_classify(pdu, 3u, PG_CONN_A_IO, &synced, &expect) == PG_CLASS_CRC);
}

static void sup_feed(struct pg_sup *s, uint32_t conn, uint16_t seq, uint32_t ms)
{
    /* The telegram this connection carries: one of another length is a crc error to a receiver that
     * looks at the length by connection, as the statement has it. */
    if (conn == PG_CONN_IO_A || conn == PG_CONN_IO_B) {
        uint8_t pdu[PG_INPUT_LEN];
        struct pg_input in = {seq, 0u, 0x01u};

        pg_input_build(&in, conn, pdu);
        (void)pg_sup_feed(s, pdu, PG_INPUT_LEN, ms);
        return;
    }
    uint8_t pdu[PG_OUTPUT_LEN];
    struct pg_output out = {seq, 0u, PG_ST_IDLE};

    pg_output_build(&out, conn, pdu);
    (void)pg_sup_feed(s, pdu, PG_OUTPUT_LEN, ms);
}

static void test_supervision(void)
{
    struct pg_sup s;

    pg_sup_init(&s, PG_CONN_A_IO, 0u);
    check("supervision starts unsynchronised", !pg_sup_ok(&s) && !pg_sup_passivated(&s));
    sup_feed(&s, PG_CONN_A_IO, 0u, 8u);
    check("supervision first good telegram syncs but valve needs 2",
          !pg_sup_ok(&s) && s.expect == 1u);
    sup_feed(&s, PG_CONN_A_IO, 1u, 16u);
    check("supervision two valid telegrams enable the valve", pg_sup_ok(&s));
    sup_feed(&s, PG_CONN_A_IO, 2u, 24u);
    check("supervision still enabled after the third", pg_sup_ok(&s));

    struct pg_sup w;

    pg_sup_init(&w, PG_CONN_A_IO, 0u);
    sup_feed(&w, PG_CONN_A_IO, 65535u, 8u);
    sup_feed(&w, PG_CONN_A_IO, 0u, 16u);
    check("supervision seq wrap 65535 -> 0 valid",
          pg_sup_ok(&w) && w.expect == 1u && w.errors[PG_ERR_SEQUENCE] == 0u);

    uint8_t pdu[PG_OUTPUT_LEN];
    struct pg_output out = {3u, 0u, PG_ST_IDLE};

    pg_output_build(&out, PG_CONN_A_IO, pdu);
    pdu[2] ^= 0x80u;
    struct pg_sup_result r = pg_sup_feed(&s, pdu, PG_OUTPUT_LEN, 32u);

    check("supervision crc error reported",
          r.cls == PG_CLASS_CRC && !r.valid && r.passivated && r.error == PG_ERR_CRC);
    check("supervision crc error passivates",
          pg_sup_passivated(&s) && !pg_sup_ok(&s) && s.errors[PG_ERR_CRC] == 1u);
    check("supervision last error is crc", s.last_error == PG_ERR_CRC && s.error_count == 1u);

    sup_feed(&s, PG_CONN_A_IO, 2u, 40u);
    sup_feed(&s, PG_CONN_A_IO, 3u, 48u);
    /* pg_sup_ok() of a passivated connection is not asked: the valve needs both answers. */
    check("supervision re-synced after 2 valid telegrams", s.synced && s.expect == 4u);
    check("supervision still passivated before reset edge", pg_sup_passivated(&s));
    check("supervision reset rising edge does nothing",
          !pg_sup_reset_edge(&s, true, false) && pg_sup_passivated(&s));
    check("supervision reset falling edge reintegrates",
          pg_sup_reset_edge(&s, false, true) && !pg_sup_passivated(&s) && pg_sup_ok(&s));

    struct pg_sup early;

    pg_sup_init(&early, PG_CONN_A_IO, 0u);
    sup_feed(&early, PG_CONN_A_IO, 0u, 8u);
    sup_feed(&early, PG_CONN_A_IO, 5u, 16u);
    check("supervision sequence error passivates",
          early.errors[PG_ERR_SEQUENCE] == 1u && pg_sup_passivated(&early));
    sup_feed(&early, PG_CONN_A_IO, 6u, 24u);
    check("supervision reset edge with 1 valid telegram no reintegration",
          !pg_sup_reset_edge(&early, false, true) && pg_sup_passivated(&early));
    sup_feed(&early, PG_CONN_A_IO, 7u, 32u);
    check("supervision reset edge with 2 valid telegrams reintegrates",
          pg_sup_reset_edge(&early, false, true) && !pg_sup_passivated(&early));

    struct pg_sup t;

    pg_sup_init(&t, PG_CONN_IO_A, 100u);
    sup_feed(&t, PG_CONN_IO_A, 0u, 108u);
    sup_feed(&t, PG_CONN_IO_A, 1u, 116u);
    check("supervision watchdog not expired at 30 ms - 1",
          !pg_sup_poll_timeout(&t, 145u) && !pg_sup_passivated(&t));
    check("supervision watchdog expires at 30 ms",
          pg_sup_poll_timeout(&t, 146u) && t.errors[PG_ERR_TIMEOUT] == 1u &&
              pg_sup_passivated(&t) && !pg_sup_ok(&t));
    check("supervision watchdog fires once per expiry",
          !pg_sup_poll_timeout(&t, 150u) && t.errors[PG_ERR_TIMEOUT] == 1u);
    sup_feed(&t, PG_CONN_IO_A, 2u, 200u);
    sup_feed(&t, PG_CONN_IO_A, 3u, 208u);
    checkv("supervision after timeout re-sync waits for reset",
           pg_sup_passivated(&t) && pg_sup_reset_edge(&t, false, true) &&
               !pg_sup_passivated(&t) && pg_sup_ok(&t),
           "synced=%d timed_out=%d passivated=%d valid_run=%u expect=%u timeout_errors=%u "
           "last_error=%u error_count=%u",
           (int)t.synced, (int)t.timed_out, (int)t.passivated, (unsigned)t.valid_run,
           (unsigned)t.expect, (unsigned)t.errors[PG_ERR_TIMEOUT],
           (unsigned)t.last_error, (unsigned)t.error_count);

    /* A swapped pair gives two sequence errors (the second one period later). */
    struct pg_sup sw;

    pg_sup_init(&sw, PG_CONN_B_IO, 0u);
    sup_feed(&sw, PG_CONN_B_IO, 0u, 8u);
    sup_feed(&sw, PG_CONN_B_IO, 2u, 16u);
    check("supervision swap first is one sequence error",
          sw.errors[PG_ERR_SEQUENCE] == 1u && !sw.synced);
    sup_feed(&sw, PG_CONN_B_IO, 1u, 24u);
    check("supervision swap delayed telegram re-syncs",
          sw.errors[PG_ERR_SEQUENCE] == 1u && sw.synced && sw.expect == 2u);
    sup_feed(&sw, PG_CONN_B_IO, 3u, 32u);
    check("supervision swap second error next period",
          sw.errors[PG_ERR_SEQUENCE] == 2u && sw.errors[PG_ERR_CRC] == 0u);
}

static const uint16_t REST = PG_IN_ESTOP_1 | PG_IN_ESTOP_2 | PG_IN_OSSD_1 | PG_IN_OSSD_2 |
                             PG_IN_TH_L_NC | PG_IN_TH_R_NC;

static void test_inputs(void)
{
    struct pg_inputs in;

    pg_inputs_init(&in);
    check("inputs after init stop at once", pg_inputs_stop_now(&in));
    pg_inputs_update(&in, REST, 0u);
    check("inputs resting state clear", pg_inputs_clear(&in) && !pg_inputs_faulted(&in));
    check("inputs resting state does not stop", !pg_inputs_stop_now(&in));
    check("inputs resting state two hand agrees", in.two_hand_ok[0] && in.two_hand_ok[1]);

    /* ESTOP_1 opens while ESTOP_2 is stuck closed: stop at once, fault after 51 ms. */
    uint16_t welded = (uint16_t)(REST & ~PG_IN_ESTOP_1);

    pg_inputs_update(&in, welded, 10u);
    check("inputs ESTOP single open stops immediately", pg_inputs_stop_now(&in));
    pg_inputs_update(&in, welded, 59u);
    check("inputs discrepancy 49 ms no fault", !pg_inputs_faulted(&in) && !pg_inputs_clear(&in));
    pg_inputs_update(&in, welded, 61u);
    check("inputs discrepancy 51 ms fault",
          in.fault[PG_PAIR_ESTOP] && pg_inputs_faulted(&in) && !pg_inputs_clear(&in));

    pg_inputs_update(&in, (uint16_t)(REST & ~(PG_IN_ESTOP_1 | PG_IN_ESTOP_2)), 70u);
    pg_inputs_update(&in, REST, 80u);
    check("inputs fault latched after both open then both closed", pg_inputs_faulted(&in));
    check("inputs rising reset edge does not clear",
          !pg_inputs_reset_edge(&in, true, false) && pg_inputs_faulted(&in));
    check("inputs falling reset edge clears after both open/close",
          pg_inputs_reset_edge(&in, false, true) && !pg_inputs_faulted(&in) && !in.lamp_reset);

    struct pg_inputs in2;

    pg_inputs_init(&in2);
    pg_inputs_update(&in2, welded, 0u);
    pg_inputs_update(&in2, welded, 51u);
    pg_inputs_update(&in2, REST, 60u);
    check("inputs reset without both-open does not clear",
          in2.fault[PG_PAIR_ESTOP] && !pg_inputs_reset_edge(&in2, false, true));

    struct pg_inputs in3;

    pg_inputs_init(&in3);
    pg_inputs_update(&in3, REST, 0u);
    uint16_t ossd_bad = (uint16_t)(REST & ~PG_IN_OSSD_1);

    pg_inputs_update(&in3, ossd_bad, 5u);
    check("inputs OSSD single off stops at once", pg_inputs_stop_now(&in3));
    pg_inputs_update(&in3, ossd_bad, 56u);
    check("inputs OSSD discrepancy fault after 51 ms", in3.fault[PG_PAIR_OSSD]);
    pg_inputs_update(&in3, (uint16_t)(REST & ~(PG_IN_OSSD_1 | PG_IN_OSSD_2)), 60u);
    pg_inputs_update(&in3, REST, 70u);
    check("inputs OSSD fault clears on reset after both open/close",
          pg_inputs_reset_edge(&in3, false, true) && !in3.fault[PG_PAIR_OSSD]);

    struct pg_inputs in4;

    pg_inputs_init(&in4);
    pg_inputs_update(&in4, REST, 0u);
    uint16_t th_bad = (uint16_t)(REST | PG_IN_TH_L_NO); /* NC stuck closed as NO closes */

    pg_inputs_update(&in4, th_bad, 10u);
    pg_inputs_update(&in4, th_bad, 59u);
    check("inputs th antivalent 49 ms no fault", !in4.fault[PG_PAIR_TH_L]);
    pg_inputs_update(&in4, th_bad, 61u);
    check("inputs th antivalent 51 ms fault", in4.fault[PG_PAIR_TH_L] && pg_inputs_faulted(&in4));

    struct pg_inputs in5;

    pg_inputs_init(&in5);
    pg_inputs_update(&in5, REST, 0u);
    uint16_t th_pressed = (uint16_t)((REST | PG_IN_TH_L_NO) & ~PG_IN_TH_L_NC);

    pg_inputs_update(&in5, th_pressed, 10u);
    check("inputs th pressed antivalent agrees",
          in5.two_hand_ok[0] && pg_inputs_clear(&in5));
}

static void test_twohand(void)
{
    struct pg_twohand th;
    bool start;

    pg_twohand_init(&th);
    check("twohand initial not held", !pg_twohand_held(&th));
    pg_twohand_update(&th, true, false, 0u);
    start = pg_twohand_update(&th, true, true, 499u);
    check("twohand both within 499 ms starts", start && pg_twohand_held(&th));
    pg_twohand_update(&th, true, false, 520u);
    check("twohand release of either stops", !pg_twohand_held(&th));
    pg_twohand_stop(&th);

    struct pg_twohand th2;

    pg_twohand_init(&th2);
    pg_twohand_update(&th2, true, false, 0u);
    start = pg_twohand_update(&th2, true, true, 501u);
    check("twohand both at 501 ms does not start", !start && !pg_twohand_held(&th2));

    struct pg_twohand th3;

    pg_twohand_init(&th3);
    start = pg_twohand_update(&th3, true, true, 1000u);
    check("twohand simultaneous press starts", start && pg_twohand_held(&th3));

    struct pg_twohand th4;

    pg_twohand_init(&th4);
    pg_twohand_update(&th4, true, true, 0u);
    pg_twohand_stop(&th4);
    start = pg_twohand_update(&th4, true, true, 10u);
    check("twohand tie-down no restart while both held",
          !start && !pg_twohand_held(&th4) && th4.need_release);
    start = pg_twohand_update(&th4, true, false, 20u);
    check("twohand tie-down one held still no restart", !start && !pg_twohand_held(&th4));
    pg_twohand_update(&th4, false, false, 30u);
    check("twohand both released rearms", pg_twohand_released(&th4) && !th4.need_release);
    pg_twohand_update(&th4, true, false, 40u);
    start = pg_twohand_update(&th4, true, true, 100u);
    check("twohand restart after release works", start && pg_twohand_held(&th4));

    struct pg_twohand th5;

    pg_twohand_init(&th5);
    pg_twohand_update(&th5, true, false, 0u);
    start = pg_twohand_update(&th5, true, true, 300u);
    check("twohand left held right first press at 300 ms starts", start && pg_twohand_held(&th5));
    pg_twohand_stop(&th5);
    pg_twohand_update(&th5, true, false, 400u);
    start = pg_twohand_update(&th5, true, true, 1500u);
    check("twohand left held 1.5 s right pressed twice no start",
          !start && !pg_twohand_held(&th5) && th5.need_release);

    struct pg_twohand th6;

    pg_twohand_init(&th6);
    pg_twohand_update(&th6, true, false, 0u);
    for (uint32_t t = 1u; t <= 600u; t++) {
        pg_twohand_update(&th6, true, false, t);
    }
    start = pg_twohand_update(&th6, true, true, 600u);
    check("twohand first held 600 ms then second no start", !start && !pg_twohand_held(&th6));
    struct pg_twohand th7;

    pg_twohand_init(&th7);
    pg_twohand_update(&th7, true, false, 0u);
    start = pg_twohand_update(&th7, true, true, 501u);
    check("twohand 501 ms is not a start", !start && !pg_twohand_held(&th7));
}

void gate_check_ex(const char *name, bool ok, const char *expr, const char *file, int line);
void gate_check_exv(const char *name, bool ok, const char *expr, const char *file, int line,
                    const char *fmt, ...);
void gate_part2_run(void);

static void test_crc(void);
static void test_pdu_vectors(void);
static void test_frame(void);
static void test_classify(void);
static void test_supervision(void);
static void test_inputs(void);
static void test_twohand(void);

int main(void)
{
    test_crc();
    test_pdu_vectors();
    test_frame();
    test_classify();
    test_supervision();
    test_inputs();
    test_twohand();
    gate_part2_run();
    printf("SUMMARY pass=%d fail=%d\n", g_pass, g_fail);
    return g_fail == 0 ? 0 : 1;
}