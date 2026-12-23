/* PressGuard sample native suite (participant starter).
 *
 * 24 checks over the eight modules, run on the host with gcc and a fake clock:
 *   cd tests && make && ./test_sample
 * Each line is PASS <name> or FAIL <name>; the last line is SUMMARY pass=N fail=M and the
 * exit code is 0 only when every check passes.
 */
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include "crossmon.h"
#include "inputs.h"
#include "pg_codec.h"
#include "pressguard.h"
#include "scan.h"
#include "stroke.h"
#include "supervision.h"
#include "twohand.h"
#include "valvemon.h"

static int g_pass;
static int g_fail;

static void check(const char *name, bool ok)
{
    if (ok) {
        g_pass++;
        printf("PASS %s\n", name);
    } else {
        g_fail++;
        printf("FAIL %s\n", name);
    }
}

static void test_codec(void)
{
    const uint8_t s[] = "123456789";
    struct pg_input in = {1u, 0x2A5Fu, 0x01u};
    struct pg_input got;
    struct pg_output out = {1u, 0x01u, PG_ST_CLOSING};
    struct pg_output go;
    uint8_t buf[PG_XSTATE_LEN];

    check("crc32 check value CBF43926", pg_crc32(s, 9u) == 0xCBF43926u);
    pg_input_build(&in, PG_CONN_IO_A, buf);
    check("input vector CRC round-trip connection A",
          pg_input_check(buf, PG_INPUT_LEN, PG_CONN_IO_A, &got) && got.seq == 1u &&
              got.inputs == 0x2A5Fu && got.io_status == 0x01u);
    pg_output_build(&out, PG_CONN_A_IO, buf);
    check("output vector round-trip A->IO",
          pg_output_check(buf, PG_OUTPUT_LEN, PG_CONN_A_IO, &go) && go.outputs == 0x01u &&
              go.ch_status == PG_ST_CLOSING && go.seq == 1u);
}

static void sup_feed(struct pg_sup *s, uint32_t conn, uint16_t seq, uint32_t ms)
{
    uint8_t pdu[PG_OUTPUT_LEN];
    struct pg_output out = {seq, 0u, PG_ST_IDLE};

    pg_output_build(&out, conn, pdu);
    (void)pg_sup_feed(s, pdu, PG_OUTPUT_LEN, ms);
}

static void test_supervision(void)
{
    struct pg_sup s;
    struct pg_sup t;

    pg_sup_init(&s, PG_CONN_A_IO, 0u);
    sup_feed(&s, PG_CONN_A_IO, 0u, 8u);
    check("supervision first good telegram syncs but valve needs 2",
          !pg_sup_ok(&s) && s.expect == 1u);
    sup_feed(&s, PG_CONN_A_IO, 1u, 16u);
    check("supervision two valid telegrams enable the valve", pg_sup_ok(&s));

    pg_sup_init(&t, PG_CONN_IO_A, 100u);
    sup_feed(&t, PG_CONN_IO_A, 0u, 108u);
    sup_feed(&t, PG_CONN_IO_A, 1u, 116u);
    check("supervision watchdog expires at 30 ms",
          pg_sup_poll_timeout(&t, 146u) && t.errors[PG_ERR_TIMEOUT] == 1u &&
              pg_sup_passivated(&t) && !pg_sup_ok(&t));
}

static const uint16_t REST = PG_IN_ESTOP_1 | PG_IN_ESTOP_2 | PG_IN_OSSD_1 | PG_IN_OSSD_2 |
                             PG_IN_TH_L_NC | PG_IN_TH_R_NC;

static void test_inputs(void)
{
    struct pg_inputs in;
    uint16_t welded = (uint16_t)(REST & ~PG_IN_ESTOP_1);

    pg_inputs_init(&in);
    pg_inputs_update(&in, REST, 0u);
    check("inputs resting state clear", pg_inputs_clear(&in) && !pg_inputs_faulted(&in));
    check("inputs resting state does not stop", !pg_inputs_stop_now(&in));

    pg_inputs_update(&in, welded, 10u);
    pg_inputs_update(&in, welded, 59u);
    pg_inputs_update(&in, welded, 61u);
    check("inputs discrepancy 51 ms fault",
          in.fault[PG_PAIR_ESTOP] && pg_inputs_faulted(&in) && !pg_inputs_clear(&in));
}

static void test_twohand(void)
{
    struct pg_twohand th;
    struct pg_twohand th3;
    struct pg_twohand th4;
    bool start;

    pg_twohand_init(&th);
    pg_twohand_update(&th, true, false, 0u);
    start = pg_twohand_update(&th, true, true, 499u);
    check("twohand both within 499 ms starts", start && pg_twohand_held(&th));

    pg_twohand_init(&th3);
    start = pg_twohand_update(&th3, true, true, 1000u);
    check("twohand simultaneous press starts", start && pg_twohand_held(&th3));

    pg_twohand_init(&th4);
    pg_twohand_update(&th4, true, true, 0u);
    pg_twohand_stop(&th4);
    pg_twohand_update(&th4, false, false, 30u);
    pg_twohand_update(&th4, true, false, 40u);
    start = pg_twohand_update(&th4, true, true, 100u);
    check("twohand restart after release works", start && pg_twohand_held(&th4));
}

/* ---- tests-only press model and two-channel rig (for the stroke, crossmon and scan checks) */
#define VALVE_CLOSE_MS 15u
#define VALVE_OPEN_MS 10u
#define SPOOL_MS 2u
#define DT_MS 4u

struct press {
    double p;
    double v;
    bool open[2];
    bool down_cmd[2];
    int timer[2];
    bool up_cmd;
    bool spool_closed[2];
    int spool_timer[2];
    bool spool_want[2];
};

static void press_init(struct press *pr)
{
    memset(pr, 0, sizeof(*pr));
    pr->spool_closed[0] = true;
    pr->spool_closed[1] = true;
}

static void press_valve(struct press *pr, unsigned ch, bool cmd)
{
    if (cmd == pr->down_cmd[ch]) {
        return;
    }
    pr->down_cmd[ch] = cmd;
    pr->timer[ch] = (int)(cmd ? VALVE_OPEN_MS : VALVE_CLOSE_MS);
    pr->spool_want[ch] = !cmd;
    pr->spool_timer[ch] = SPOOL_MS;
}

static void press_step(struct press *pr)
{
    bool effective = pr->open[0] && pr->open[1];
    double target;

    if (effective) {
        target = (400.0 - pr->p) > 6.0 ? 250.0 : 10.0;
    } else if (pr->up_cmd) {
        target = -300.0;
    } else {
        target = 0.0;
    }
    double dv = target - pr->v;
    double max_dv = 5000.0 * (double)DT_MS / 1000.0;

    if (dv > max_dv) {
        dv = max_dv;
    } else if (dv < -max_dv) {
        dv = -max_dv;
    }
    pr->v += dv;
    pr->p += pr->v * (double)DT_MS / 1000.0;
    if (pr->p < 0.0) {
        pr->p = 0.0;
        if (pr->v < 0.0) {
            pr->v = 0.0;
        }
    }
    if (pr->p > 400.0) {
        pr->p = 400.0;
        if (pr->v > 0.0) {
            pr->v = 0.0;
        }
    }
}

static void press_tick(struct press *pr)
{
    for (unsigned ch = 0; ch < 2; ch++) {
        if (pr->timer[ch] > 0) {
            pr->timer[ch]--;
            if (pr->timer[ch] == 0) {
                pr->open[ch] = pr->down_cmd[ch];
            }
        }
        if (pr->spool_timer[ch] > 0) {
            pr->spool_timer[ch]--;
            if (pr->spool_timer[ch] == 0) {
                pr->spool_closed[ch] = pr->spool_want[ch];
            }
        }
    }
}

static uint16_t press_inputs(const struct press *pr, uint16_t base)
{
    uint16_t raw = base;

    if ((400.0 - pr->p) <= 6.0) {
        raw |= PG_IN_MUTE_ZONE;
    }
    if (pr->p <= 0.5) {
        raw |= PG_IN_TDC;
    }
    if (pr->p >= 399.5) {
        raw |= PG_IN_BDC;
    }
    if (pr->spool_closed[0]) {
        raw |= PG_IN_VALVE_A_CLOSED;
    }
    if (pr->spool_closed[1]) {
        raw |= PG_IN_VALVE_B_CLOSED;
    }
    return raw;
}

struct rig {
    struct pg_scan ch[2];
    struct press press;
    uint32_t now;
    uint16_t base;
    uint16_t clear_mask;
    uint16_t io_seq;
    uint16_t last_inputs[2];
};

static void rig_init(struct rig *r)
{
    memset(r, 0, sizeof(*r));
    press_init(&r->press);
    r->base = PG_IN_ESTOP_1 | PG_IN_ESTOP_2 | PG_IN_OSSD_1 | PG_IN_OSSD_2 | PG_IN_TH_L_NC |
              PG_IN_TH_R_NC;
    pg_scan_init(&r->ch[0], false, 0);
    pg_scan_init(&r->ch[1], true, 0);
    r->last_inputs[0] = press_inputs(&r->press, r->base);
    r->last_inputs[1] = r->last_inputs[0];
}

static void rig_send_inputs(struct rig *r)
{
    uint16_t raw = (uint16_t)(press_inputs(&r->press, r->base) & ~r->clear_mask);

    for (unsigned c = 0; c < 2; c++) {
        struct pg_input pin = {r->io_seq, raw, PG_IO_STATUS_HEALTHY};
        uint8_t pdu[PG_INPUT_LEN];

        pg_input_build(&pin, c ? PG_CONN_IO_B : PG_CONN_IO_A, pdu);
        (void)pg_scan_input(&r->ch[c], pdu, PG_INPUT_LEN, r->now);
        r->last_inputs[c] = raw;
    }
    r->io_seq++;
}

static void rig_step(struct rig *r, struct pg_scan_out out[2])
{
    for (unsigned c = 0; c < 2; c++) {
        pg_scan(&r->ch[c], r->now, &out[c]);
    }
    for (unsigned c = 0; c < 2; c++) {
        if (out[c].send_xstate) {
            (void)pg_scan_xstate(&r->ch[1 - c], out[c].xstate, PG_XSTATE_LEN, r->now);
        }
    }
    press_valve(&r->press, 0, (out[0].outputs & PG_OUT_VALVE_DOWN) != 0u);
    press_valve(&r->press, 1, (out[1].outputs & PG_OUT_VALVE_DOWN) != 0u);
    r->press.up_cmd = (out[0].outputs & PG_OUT_VALVE_UP) != 0u;
    r->now += DT_MS;
    press_tick(&r->press);
    press_step(&r->press);
}

static void press_twohand(struct rig *r, bool left, bool right)
{
    r->base &= (uint16_t)~(PG_IN_TH_L_NO | PG_IN_TH_L_NC | PG_IN_TH_R_NO | PG_IN_TH_R_NC);
    if (left) {
        r->base |= PG_IN_TH_L_NO;
    } else {
        r->base |= PG_IN_TH_L_NC;
    }
    if (right) {
        r->base |= PG_IN_TH_R_NO;
    } else {
        r->base |= PG_IN_TH_R_NC;
    }
}

static void test_stroke(void)
{
    struct rig r;
    struct pg_scan_out out[2];
    uint8_t states[4000];
    unsigned n = 0;
    bool both_closing = false;
    bool sequence_ok = false;
    bool booted = false;

    rig_init(&r);
    for (int i = 0; i < 3; i++) {
        rig_send_inputs(&r);
        rig_step(&r, out);
    }
    booted = out[0].state == PG_ST_IDLE && out[1].state == PG_ST_IDLE;
    (void)booted;
    press_twohand(&r, true, true);
    for (int i = 0; i < 2000; i++) {
        rig_send_inputs(&r);
        rig_step(&r, out);
        if (n == 0 || states[n - 1] != out[0].state) {
            if (n < sizeof(states)) {
                states[n++] = out[0].state;
            }
        }
        if (out[0].state == PG_ST_CLOSING && out[1].state == PG_ST_CLOSING) {
            both_closing = true;
        }
        if (both_closing && out[0].state == PG_ST_IDLE && r.press.p <= 0.5) {
            break;
        }
    }
    check("normal cycle: closing starts on two-hand", both_closing);
    sequence_ok = n >= 4 && states[0] == PG_ST_CLOSING && states[1] == PG_ST_MUTED &&
                  states[2] == PG_ST_DWELL;
    check("normal cycle: opening states IDLE -> CLOSING -> MUTED -> DWELL", sequence_ok);

    struct rig r8;
    bool off = false;
    uint32_t t_e = 0;
    uint32_t t_off = 0;

    rig_init(&r8);
    for (int i = 0; i < 3; i++) {
        rig_send_inputs(&r8);
        rig_step(&r8, out);
    }
    press_twohand(&r8, true, true);
    for (int i = 0; i < 500 && !off; i++) {
        rig_send_inputs(&r8);
        rig_step(&r8, out);
        if (r8.press.p >= 50.0 && (r8.base & PG_IN_TH_L_NO)) {
            r8.base &= (uint16_t)~(PG_IN_ESTOP_1 | PG_IN_ESTOP_2);
            t_e = r8.now;
            rig_send_inputs(&r8);
            rig_step(&r8, out);
            off = (out[0].outputs & (PG_OUT_VALVE_DOWN | PG_OUT_VALVE_UP)) == 0u &&
                  (out[1].outputs & PG_OUT_VALVE_DOWN) == 0u;
            t_off = r8.now;
            break;
        }
    }
    check("O8 e-stop during closing: both valves off", off && (t_off - t_e) <= 4u + DT_MS);
}

static void test_valvemon(void)
{
    struct pg_valvemon vm;
    struct pg_valvemon vm2;
    struct pg_valvemon vm3;
    struct pg_valvemon vm4;
    struct pg_valvemon vm5;
    bool f31;
    bool g31;
    bool ok = true;

    pg_valvemon_init(&vm2);
    for (uint32_t t = 0; t <= 29; t++) {
        (void)pg_valvemon_update(&vm2, true, true, t);
    }
    f31 = pg_valvemon_update(&vm2, true, true, 31u);
    check("valvemon ON direction 31 ms LOCKOUT", f31 && vm2.fault_latched);

    pg_valvemon_init(&vm4);
    for (uint32_t t = 0; t <= 29; t++) {
        (void)pg_valvemon_update(&vm4, false, false, t);
    }
    g31 = pg_valvemon_update(&vm4, false, false, 31u);
    check("valvemon OFF direction 31 ms LOCKOUT", g31 && vm4.fault_latched);

    pg_valvemon_init(&vm5);
    for (uint32_t t = 0; t <= 100; t++) {
        bool cmd = (t / 20u) % 2u == 0u;

        if (pg_valvemon_update(&vm5, cmd, !cmd, t)) {
            ok = false;
        }
    }
    check("valvemon switch following the command does not fault", ok);
    (void)vm;
    (void)vm3;
}

static void test_crossmon(void)
{
    struct pg_crossmon cm;
    uint8_t pdu[PG_XSTATE_LEN];
    struct pg_xstate partner = {0, 0, PG_ST_CLOSING, 0, 0};
    bool f21 = false;
    bool s21 = false;

    pg_crossmon_init(&cm, false, 0);
    pg_xstate_build(&partner, PG_CONN_B_A, pdu);
    (void)pg_crossmon_rx(&cm, pdu, PG_XSTATE_LEN, 0);
    for (uint32_t t = 0; t <= 21; t++) {
        (void)pg_crossmon_compare(&cm, true, t);
    }
    f21 = pg_crossmon_fault(&cm);
    check("crossmon mismatch 21 ms: SAFE/LOCKOUT", f21);

    struct pg_crossmon cs;

    pg_crossmon_init(&cs, false, 0);
    struct pg_xstate idle = {0, 0, PG_ST_IDLE, 0, 0};

    pg_xstate_build(&idle, PG_CONN_B_A, pdu);
    (void)pg_crossmon_rx(&cs, pdu, PG_XSTATE_LEN, 0);
    for (uint32_t t = 0; t <= 21; t++) {
        (void)pg_crossmon_compare(&cs, false, t);
    }
    s21 = pg_crossmon_fault(&cs);
    check("crossmon XSTATE silence 21 ms: SAFE/LOCKOUT", s21);

    struct rig r;
    struct pg_scan_out out[2];
    bool safe_a = false;

    rig_init(&r);
    for (int i = 0; i < 3; i++) {
        rig_send_inputs(&r);
        rig_step(&r, out);
    }
    press_twohand(&r, true, true);
    for (int i = 0; i < 12 && !safe_a; i++) {
        rig_send_inputs(&r);
        pg_scan(&r.ch[0], r.now, &out[0]);
        pg_scan(&r.ch[1], r.now, &out[1]);
        if (out[0].send_xstate && (out[0].outputs & PG_OUT_VALVE_DOWN)) {
            struct pg_xstate gx;

            pg_xstate_check(out[1].xstate, PG_XSTATE_LEN, PG_CONN_B_A, &gx);
            gx.outputs &= (uint8_t)~PG_OUT_VALVE_DOWN;
            uint8_t forged[PG_XSTATE_LEN];

            pg_xstate_build(&gx, PG_CONN_B_A, forged);
            (void)pg_scan_xstate(&r.ch[0], forged, PG_XSTATE_LEN, r.now);
        }
        r.now += DT_MS;
        press_step(&r.press);
        if (out[0].state == PG_ST_SAFE) {
            safe_a = true;
        }
    }
    check("scan crossmon: valve decision conflict > 20 ms -> channel A SAFE", safe_a);
}

static void test_scan(void)
{
    struct rig r;
    struct pg_scan_out out[2];
    bool first = true;
    bool first_s = true;
    uint32_t last_tx = 0;
    uint32_t prev_s = 0;
    int xframes = 0;
    int sframe = 0;
    bool period4 = true;
    bool period100 = true;

    rig_init(&r);
    for (int i = 0; i < 100; i++) {
        rig_send_inputs(&r);
        rig_step(&r, out);
        if (out[0].send_xstate) {
            if (!first && r.now - last_tx != 4u) {
                period4 = false;
            }
            first = false;
            last_tx = r.now;
            xframes++;
        }
        if (out[0].send_status) {
            if (!first_s && r.now - prev_s != 100u) {
                period100 = false;
            }
            first_s = false;
            prev_s = r.now;
            sframe++;
        }
    }
    check("XSTATE transmitted every 4 ms", period4 && xframes == 100);
    check("HMI STATUS transmitted every 100 ms", period100 && sframe == 4);

    struct rig rv;
    bool fault = false;

    rig_init(&rv);
    for (int i = 0; i < 3; i++) {
        rig_send_inputs(&rv);
        rig_step(&rv, out);
    }
    rv.clear_mask = PG_IN_VALVE_B_CLOSED;
    for (int i = 0; i < 20; i++) {
        rig_send_inputs(&rv);
        rig_step(&rv, out);
        if (out[1].state == PG_ST_LOCKOUT && (out[1].outputs & PG_OUT_LAMP_LOCKOUT)) {
            fault = true;
        }
    }
    check("scan valve monitor: stuck spool switch on channel B -> LOCKOUT, LAMP_LOCKOUT", fault);
}

int main(void)
{
    test_codec();
    test_supervision();
    test_inputs();
    test_twohand();
    test_stroke();
    test_valvemon();
    test_crossmon();
    test_scan();
    printf("SUMMARY pass=%d fail=%d\n", g_pass, g_fail);
    return g_fail == 0 ? 0 : 1;
}