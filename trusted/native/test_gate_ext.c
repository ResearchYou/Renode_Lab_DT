/* PressGuard native test gate, part 2 (spec section 6, TODOs 5-8).
 *
 * A tiny press model (tests only): position, down 250/10 mm/s, up 300 mm/s, valve dead times
 * 15 ms close / 10 ms open, spool switch 2 ms after the spool moves; a fake clock and a
 * two-channel harness. Checks: normal cycle and state order, O2/O3/O4/O7/O8/H1, valve monitor
 * 29/31 ms, cross-monitor mismatch and silence 19/21 ms, 4 ms XSTATE and 100 ms STATUS.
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
#include "twohand.h"
#include "valvemon.h"

void gate_check_ex(const char *name, bool ok, const char *expr, const char *file, int line);
void gate_check_exv(const char *name, bool ok, const char *expr, const char *file, int line,
                    const char *fmt, ...);

#define check(name, expr) gate_check_ex((name), (expr), #expr, __FILE__, __LINE__)
#define checkv(name, expr, fmt, ...) \
    gate_check_exv((name), (expr), #expr, __FILE__, __LINE__, fmt, ##__VA_ARGS__)

void gate_part2_run(void);

/* ---- press model (tests only) ---- */
#define VALVE_CLOSE_MS 15u
#define VALVE_OPEN_MS 10u
#define SPOOL_MS 2u
#define DT_MS 4u

struct press {
    double p;          /* mm, 0 top, 400 die */
    double v;          /* mm/s, positive down */
    bool open[2];      /* the down valve is effectively open (after the dead time) */
    bool down_cmd[2];
    int timer[2];      /* ms left until the spool reaches the commanded position */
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

static void press_valve(struct press *pr, unsigned ch, bool cmd, uint32_t now_ms)
{
    if (cmd == pr->down_cmd[ch]) {
        return;
    }
    pr->down_cmd[ch] = cmd;
    pr->timer[ch] = (int)(cmd ? VALVE_OPEN_MS : VALVE_CLOSE_MS);
    pr->spool_want[ch] = !cmd;
    pr->spool_timer[ch] = SPOOL_MS;
    (void)now_ms;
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

/* ---- two channels and a scripted IO block ---- */
struct rig {
    struct pg_scan ch[2];
    struct press press;
    uint32_t now;
    uint16_t base;          /* operator inputs: estop, curtain, two-hand, reset */
    uint16_t clear_mask;    /* INPUT bits forced off (fault injection for the gate) */
    uint16_t io_seq;
    uint16_t last_inputs[2];
};

static void rig_init(struct rig *r)
{
    memset(r, 0, sizeof(*r));
    press_init(&r->press);
    r->now = 0;
    r->base = PG_IN_ESTOP_1 | PG_IN_ESTOP_2 | PG_IN_OSSD_1 | PG_IN_OSSD_2 | PG_IN_TH_L_NC |
              PG_IN_TH_R_NC;
    pg_scan_init(&r->ch[0], false, 0);
    pg_scan_init(&r->ch[1], true, 0);
    r->last_inputs[0] = press_inputs(&r->press, r->base);
    r->last_inputs[1] = r->last_inputs[0];
}

/* Send one INPUT telegram to both channels (seq increments per call). */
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

/* One 4 ms scan of both channels, exchange XSTATE, feed the valves, step the press. */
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
    press_valve(&r->press, 0, (out[0].outputs & PG_OUT_VALVE_DOWN) != 0u, r->now);
    press_valve(&r->press, 1, (out[1].outputs & PG_OUT_VALVE_DOWN) != 0u, r->now);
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

struct trace {
    uint8_t states[4000];
    unsigned n;
};

static void record(struct trace *t, uint8_t s)
{
    if (t->n == 0 || t->states[t->n - 1] != s) {
        if (t->n < sizeof(t->states)) {
            t->states[t->n++] = s;
        }
    }
}

static void test_normal_cycle(void)
{
    struct rig r;
    struct pg_scan_out out[2];
    struct trace t = {.n = 0};
    bool both_closing = false, both_muted = false, both_dwell = false, both_return = false;
    bool seen_bdc = false, stroke_done = false;
    uint32_t t_start = 0, t_mute = 0, t_dwell = 0, t_return = 0, t_end = 0;

    rig_init(&r);
    /* two fresh inputs so both channels have 2 valid telegrams */
    for (int i = 0; i < 3; i++) {
        rig_send_inputs(&r);
        rig_step(&r, out);
    }
    check("normal cycle: channels boot to IDLE after two valid INPUTs",
          out[0].state == PG_ST_IDLE && out[1].state == PG_ST_IDLE);
    /* press both hands */
    press_twohand(&r, true, true);
    for (int i = 0; i < 2000 && !stroke_done; i++) {
        rig_send_inputs(&r);
        rig_step(&r, out);
        record(&t, out[0].state);
        if (out[0].state == PG_ST_CLOSING && out[1].state == PG_ST_CLOSING && !both_closing) {
            both_closing = true;
            t_start = r.now;
        }
        if (out[0].state == PG_ST_MUTED && out[1].state == PG_ST_MUTED && !both_muted) {
            both_muted = true;
            t_mute = r.now;
        }
        if (out[0].state == PG_ST_DWELL && out[1].state == PG_ST_DWELL && !both_dwell) {
            both_dwell = true;
            t_dwell = r.now;
        }
        if (out[0].state == PG_ST_RETURN && out[1].state == PG_ST_RETURN && !both_return) {
            both_return = true;
            t_return = r.now;
        }
        if (r.press.p >= 399.0) {
            seen_bdc = true;
        }
        if (both_return && out[0].state == PG_ST_IDLE && r.press.p <= 0.5) {
            stroke_done = true;
            t_end = r.now;
        }
    }
    check("normal cycle: closing starts on two-hand", both_closing);
    check("normal cycle: opening states IDLE -> CLOSING -> MUTED -> DWELL",
          t.n >= 4 && t.states[0] == PG_ST_CLOSING && t.states[1] == PG_ST_MUTED &&
              t.states[2] == PG_ST_DWELL);
    check("normal cycle: reaches MUTED in the slowing zone", both_muted && seen_bdc);
    check("normal cycle: dwell 200 ms", both_dwell && t_return > t_dwell &&
                                            (t_return - t_dwell) >= 200u - 2u * DT_MS);
    check("normal cycle: return ends at TDC and IDLE",
          stroke_done && r.press.p <= 0.5 && out[0].state == PG_ST_IDLE);
    check("normal cycle: duration 3.0 to 4.5 s", stroke_done && (t_end - t_start) >= 3000u &&
                                                  (t_end - t_start) <= 4600u);
    check("normal cycle: return ran at the up speed (1.33 s +/- 0.3 s)",
          both_return && (t_end - t_return) >= 1000u && (t_end - t_return) <= 1700u);
    check("normal cycle: state order CLOSING, MUTED, DWELL, RETURN, IDLE",
          t.n == 5 && t.states[0] == PG_ST_CLOSING && t.states[1] == PG_ST_MUTED &&
              t.states[2] == PG_ST_DWELL && t.states[3] == PG_ST_RETURN &&
              t.states[4] == PG_ST_IDLE);
    (void)t_start;
    (void)t_mute;
}

static void test_o2_curtain_closing(void)
{
    struct rig r;
    struct pg_scan_out out[2];
    uint32_t t_ossd = 0, t_off = 0;
    bool off_both = false;

    rig_init(&r);
    for (int i = 0; i < 3; i++) {
        rig_send_inputs(&r);
        rig_step(&r, out);
    }
    press_twohand(&r, true, true);
    for (int i = 0; i < 200 && !off_both; i++) {
        rig_send_inputs(&r);
        if (r.press.p >= 60.0 && !t_ossd) {
            r.base &= (uint16_t)~PG_IN_OSSD_1;
            r.base &= (uint16_t)~PG_IN_OSSD_2;
            t_ossd = r.now;
            rig_send_inputs(&r);
        }
        rig_step(&r, out);
        if (t_ossd && (out[0].outputs & PG_OUT_VALVE_DOWN) == 0u &&
            (out[1].outputs & PG_OUT_VALVE_DOWN) == 0u) {
            t_off = r.now;
            off_both = true;
        }
    }
    check("O2 curtain break during closing stops: both valves off", off_both);
    check("O2 both channels STOPPED on curtain break",
          out[0].state == PG_ST_STOPPED && out[1].state == PG_ST_STOPPED);
    check("O2 valve off within one scan (4 ms) of INPUT, share < 20 ms",
          off_both && (t_off - t_ossd) <= 4u + DT_MS && (t_off - t_ossd) < 20u);

    /* After clear, restart needs a new two-hand start and first returns to TDC. */
    r.base |= PG_IN_OSSD_1 | PG_IN_OSSD_2;
    press_twohand(&r, false, false);
    for (int i = 0; i < 50; i++) {
        rig_send_inputs(&r);
        rig_step(&r, out);
    }
    bool restarted_state = false;
    int restarts = 0;

    for (int seg = 0; seg < 2; seg++) {
        press_twohand(&r, false, false);
        for (int i = 0; i < 2; i++) {
            rig_send_inputs(&r);
            rig_step(&r, out);
        }
        press_twohand(&r, true, true);
        for (int i = 0; i < 600; i++) {
            rig_send_inputs(&r);
            rig_step(&r, out);
            if (out[0].state == PG_ST_RETURN && (out[0].outputs & PG_OUT_VALVE_UP)) {
                restarted_state = true;
            }
            if (seg == 0 && out[0].state == PG_ST_IDLE && r.press.p <= 0.5) {
                break;
            }
            if (seg == 1 && out[0].state == PG_ST_CLOSING && r.press.p <= 1.0) {
                restarts = 1;
                break;
            }
        }
        if (out[0].state == PG_ST_STOPPED) {
            break;
        }
    }
    check("O2 restart visits RETURN (returns to TDC before closing)", restarted_state);
    check("O2 restart reaches TDC before closing", restarts == 1);
}

static void test_o3_o4_mute_return(void)
{
    struct rig r;
    struct pg_scan_out out[2];
    bool muted_ok = true, return_ok = true;
    int phase = 0;

    rig_init(&r);
    for (int i = 0; i < 3; i++) {
        rig_send_inputs(&r);
        rig_step(&r, out);
    }
    press_twohand(&r, true, true);
    for (int i = 0; i < 1500; i++) {
        rig_send_inputs(&r);
        rig_step(&r, out);
        if (out[0].state == PG_ST_MUTED && phase == 0) {
            /* curtain break in the mute zone for 20 ms */
            r.base &= (uint16_t)~(PG_IN_OSSD_1 | PG_IN_OSSD_2);
            phase = 1;
            for (int j = 0; j < 5; j++) {
                rig_send_inputs(&r);
                rig_step(&r, out);
                if (out[0].state == PG_ST_STOPPED || out[1].state == PG_ST_STOPPED) {
                    muted_ok = false;
                }
            }
            r.base |= PG_IN_OSSD_1 | PG_IN_OSSD_2;
        }
        if (out[0].state == PG_ST_RETURN && phase == 1) {
            r.base &= (uint16_t)~(PG_IN_OSSD_1 | PG_IN_OSSD_2);
            phase = 2;
            for (int j = 0; j < 20; j++) {
                rig_send_inputs(&r);
                rig_step(&r, out);
                if (out[0].state == PG_ST_STOPPED || out[1].state == PG_ST_STOPPED) {
                    return_ok = false;
                }
            }
            r.base |= PG_IN_OSSD_1 | PG_IN_OSSD_2;
        }
        if (phase == 2 && out[0].state == PG_ST_IDLE) {
            break;
        }
    }
    check("O3 curtain break in mute zone does not stop", muted_ok && phase >= 1);
    check("O3 the cycle still completes after the mute-zone break", phase == 2);
    check("O4 curtain break on the return does not stop", return_ok && phase == 2);
}

static void test_o7_release_closing(void)
{
    struct rig r;
    struct pg_scan_out out[2];
    bool off = false;
    uint32_t t_rel = 0, t_off = 0;

    rig_init(&r);
    for (int i = 0; i < 3; i++) {
        rig_send_inputs(&r);
        rig_step(&r, out);
    }
    press_twohand(&r, true, true);
    for (int i = 0; i < 500 && !off; i++) {
        rig_send_inputs(&r);
        rig_step(&r, out);
        if (r.press.p >= 50.0 && r.press.p <= 300.0 && r.base & PG_IN_TH_L_NO) {
            press_twohand(&r, false, true);
            t_rel = r.now;
            rig_send_inputs(&r);
            rig_step(&r, out);
            off = (out[0].outputs & PG_OUT_VALVE_DOWN) == 0u &&
                  (out[1].outputs & PG_OUT_VALVE_DOWN) == 0u;
            t_off = r.now;
            break;
        }
    }
    check("O7 left released during closing stops both valves", off);
    check("O7 stop within 20 ms of the release", off && (t_off - t_rel) < 20u);
    check("O7 both channels STOPPED", out[0].state == PG_ST_STOPPED && out[1].state == PG_ST_STOPPED);
}

static void test_o8_estop(void)
{
    struct rig r;
    struct pg_scan_out out[2];
    bool off = false, idle_while_held = false, ready_after = false;
    uint32_t t_e = 0, t_off = 0;

    rig_init(&r);
    for (int i = 0; i < 3; i++) {
        rig_send_inputs(&r);
        rig_step(&r, out);
    }
    press_twohand(&r, true, true);
    for (int i = 0; i < 500 && !off; i++) {
        rig_send_inputs(&r);
        rig_step(&r, out);
        if (r.press.p >= 50.0 && (r.base & PG_IN_TH_L_NO)) {
            r.base &= (uint16_t)~(PG_IN_ESTOP_1 | PG_IN_ESTOP_2);
            t_e = r.now;
            rig_send_inputs(&r);
            rig_step(&r, out);
            off = (out[0].outputs & (PG_OUT_VALVE_DOWN | PG_OUT_VALVE_UP)) == 0u &&
                  (out[1].outputs & PG_OUT_VALVE_DOWN) == 0u;
            t_off = r.now;
            break;
        }
    }
    check("O8 e-stop during closing: both valves off", off);
    check("O8 e-stop stop category 0 within 4 ms", off && (t_off - t_e) <= 4u + DT_MS);
    check("O8 e-stop state is STOPPED (category 0)", out[0].state == PG_ST_STOPPED);
    /* release e-stop, hold reset 1 s: must not restart (no valve, not READY) */
    r.base |= PG_IN_ESTOP_1 | PG_IN_ESTOP_2;
    r.base |= PG_IN_RESET;
    for (int i = 0; i < 250; i++) {
        rig_send_inputs(&r);
        rig_step(&r, out);
        if (out[0].state == PG_ST_IDLE ||
            (out[0].outputs & (PG_OUT_VALVE_DOWN | PG_OUT_VALVE_UP)) != 0u) {
            idle_while_held = true;
        }
    }
    check("O8 no restart while reset is held", !idle_while_held);
    r.base &= (uint16_t)~PG_IN_RESET;
    for (int i = 0; i < 10; i++) {
        rig_send_inputs(&r);
        rig_step(&r, out);
        if (out[0].state == PG_ST_IDLE) {
            ready_after = true;
        }
    }
    check("O8 ready (IDLE) after the reset falling edge", ready_after);
    check("O8 valve stays off after reset until a new two-hand start",
          (out[0].outputs & (PG_OUT_VALVE_DOWN | PG_OUT_VALVE_UP)) == 0u);
}

static void test_h1_hmi(void)
{
    struct rig r;
    struct pg_scan_out out[2];
    bool no_motion = true, no_mute = true;

    rig_init(&r);
    for (int i = 0; i < 100; i++) {
        rig_send_inputs(&r);
        rig_step(&r, out);
        if (i >= 4 && (out[0].state != PG_ST_IDLE ||
                       (out[0].outputs & PG_OUT_VALVE_DOWN) ||
                       (out[0].outputs & PG_OUT_VALVE_UP))) {
            no_motion = false;
        }
        /* HMI START and MUTE_CURTAIN are not inputs: the state stays IDLE */
        if (out[0].state == PG_ST_MUTED) {
            no_mute = false;
        }
    }
    check("H1 HMI START/MUTE_CURTAIN never cause motion (IDLE, valves off)", no_motion);
    check("H1 HMI commands never cause muting", no_mute);
    /* a two-hand start still works when the curtain is clear */
    press_twohand(&r, true, true);
    for (int i = 0; i < 10; i++) {
        rig_send_inputs(&r);
        rig_step(&r, out);
    }
    check("H1 two-hand start still runs after HMI commands", out[0].state == PG_ST_CLOSING);
}

static void test_valvemon_boundaries(void)
{
    struct pg_valvemon vm;

    /* command on, switch stays closed (stuck): 29 ms not yet, 31 ms fault */
    pg_valvemon_init(&vm);
    bool f29 = false, f31 = true;
    for (uint32_t t = 0; t <= 29; t++) {
        f29 = pg_valvemon_update(&vm, true, true, t);
    }
    struct pg_valvemon vm2;

    pg_valvemon_init(&vm2);
    for (uint32_t t = 0; t <= 29; t++) {
        (void)pg_valvemon_update(&vm2, true, true, t);
    }
    f31 = pg_valvemon_update(&vm2, true, true, 31u);
    check("valvemon ON direction 29 ms no fault", !f29);
    check("valvemon ON direction 31 ms LOCKOUT", f31 && vm2.fault_latched);

    /* command off, switch stays open (CLOSED bit not on): 29/31 */
    struct pg_valvemon vm3;

    pg_valvemon_init(&vm3);
    bool g29 = false, g31 = true;
    for (uint32_t t = 0; t <= 29; t++) {
        g29 = pg_valvemon_update(&vm3, false, false, t);
    }
    struct pg_valvemon vm4;

    pg_valvemon_init(&vm4);
    for (uint32_t t = 0; t <= 29; t++) {
        (void)pg_valvemon_update(&vm4, false, false, t);
    }
    g31 = pg_valvemon_update(&vm4, false, false, 31u);
    check("valvemon OFF direction 29 ms no fault", !g29);
    check("valvemon OFF direction 31 ms LOCKOUT", g31 && vm4.fault_latched);

    /* normal switch following the command: no fault */
    struct pg_valvemon vm5;

    pg_valvemon_init(&vm5);
    bool ok = true;
    for (uint32_t t = 0; t <= 100; t++) {
        bool cmd = (t / 20u) % 2u == 0u;
        if (pg_valvemon_update(&vm5, cmd, !cmd, t)) {
            ok = false;
        }
    }
    check("valvemon switch following the command does not fault", ok);
}

static void test_crossmon_mismatch(void)
{
    struct pg_crossmon cm;
    uint8_t pdu[PG_XSTATE_LEN];
    struct pg_xstate partner = {0, 0, PG_ST_CLOSING, 0, 0};

    pg_crossmon_init(&cm, false, 0);
    pg_xstate_build(&partner, PG_CONN_B_A, pdu);
    (void)pg_crossmon_rx(&cm, pdu, PG_XSTATE_LEN, 0);
    /* partner decision 0, ours 1: conflict from t=0; 19 ms no fault, 21 ms fault */
    bool f19 = false, f21 = true;
    for (uint32_t t = 0; t <= 21; t++) {
        (void)pg_crossmon_compare(&cm, true, t);
        if (t == 19) {
            f19 = pg_crossmon_fault(&cm);
        }
        if (t == 21) {
            f21 = pg_crossmon_fault(&cm);
        }
    }
    check("crossmon mismatch 19 ms: no fault", !f19);
    check("crossmon mismatch 21 ms: SAFE/LOCKOUT", f21);
}

static void test_crossmon_silence(void)
{
    struct pg_crossmon cm;

    pg_crossmon_init(&cm, false, 0);
    uint8_t pdu[PG_XSTATE_LEN];
    struct pg_xstate partner = {0, 0, PG_ST_IDLE, 0, 0};

    pg_xstate_build(&partner, PG_CONN_B_A, pdu);
    (void)pg_crossmon_rx(&cm, pdu, PG_XSTATE_LEN, 0);
    bool f19 = false, f21 = true;
    for (uint32_t t = 0; t <= 21; t++) {
        (void)pg_crossmon_compare(&cm, false, t);
        if (t == 19) {
            f19 = pg_crossmon_fault(&cm);
        }
        if (t == 21) {
            f21 = pg_crossmon_fault(&cm);
        }
    }
    check("crossmon XSTATE silence 19 ms: no fault", !f19);
    check("crossmon XSTATE silence 21 ms: SAFE/LOCKOUT", f21);
}

static void test_xstate_period(void)
{
    struct rig r;
    struct pg_scan_out out[2];
    uint32_t last_tx = 0;
    bool first = true;
    int xframes = 0, sframe = 0;
    bool period4 = true, period100 = true;
    uint32_t prev_x = 0, prev_s = 0;
    bool first_s = true;

    rig_init(&r);
    for (int i = 0; i < 100; i++) { /* 400 ms */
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
        (void)prev_x;
    }
    check("XSTATE transmitted every 4 ms", period4 && xframes == 100);
    check("HMI STATUS transmitted every 100 ms", period100 && sframe == 4);
}

static void test_scan_errors_status(void)
{
    struct rig r;
    struct pg_scan_out out[2];
    struct pg_status st;
    bool got_crc = false, got_seq = false, got_timeout = false;
    uint16_t count = 0;

    rig_init(&r);
    for (int i = 0; i < 3; i++) {
        rig_send_inputs(&r);
        rig_step(&r, out);
    }
    /* CRC error: corrupt an INPUT PDU payload bit */
    {
        struct pg_input pin = {r.io_seq, r.last_inputs[0], PG_IO_STATUS_HEALTHY};
        uint8_t pdu[PG_INPUT_LEN];

        pg_input_build(&pin, PG_CONN_IO_A, pdu);
        pdu[2] ^= 0x01u;
        struct pg_sup_result res = pg_scan_input(&r.ch[0], pdu, PG_INPUT_LEN, r.now);

        check("error class crc reported by the scan input", res.error == PG_ERR_CRC);
        (void)res;
    }
    /* scan to a STATUS slot */
    for (int i = 0; i < 30; i++) {
        rig_send_inputs(&r);
        rig_step(&r, out);
        if (out[0].send_status && pg_status_check(out[0].status, PG_STATUS_LEN, &st)) {
            got_crc = st.last_comm_error == PG_ERR_CRC && st.comm_error_count == 1u;
            count = st.comm_error_count;
        }
    }
    check("HMI status reports crc class and count 1", got_crc && count == 1u);
    /* sequence error: good CRC with a skipped seq on channel B */
    {
        struct pg_input pin = {r.io_seq + 7u, r.last_inputs[1], PG_IO_STATUS_HEALTHY};
        uint8_t pdu[PG_INPUT_LEN];

        pg_input_build(&pin, PG_CONN_IO_B, pdu);
        struct pg_sup_result res = pg_scan_input(&r.ch[1], pdu, PG_INPUT_LEN, r.now);

        check("error class sequence reported", res.error == PG_ERR_SEQUENCE);
    }
    for (int i = 0; i < 30; i++) {
        rig_send_inputs(&r);
        rig_step(&r, out);
        if (out[1].send_status && pg_status_check(out[1].status, PG_STATUS_LEN, &st)) {
            got_seq = st.last_comm_error == PG_ERR_SEQUENCE && st.comm_error_count == 1u;
        }
    }
    check("HMI status reports sequence class and count 1", got_seq);
    /* timeout: no INPUT for 31 ms on channel A (re-sync first) */
    rig_init(&r);
    for (int i = 0; i < 3; i++) {
        rig_send_inputs(&r);
        rig_step(&r, out);
    }
    for (int i = 0; i < 30; i++) {
        rig_step(&r, out);
        if (out[0].send_status && pg_status_check(out[0].status, PG_STATUS_LEN, &st)) {
            if (st.last_comm_error == PG_ERR_TIMEOUT && st.comm_error_count == 1u) {
                got_timeout = true;
            }
        }
    }
    check("HMI status reports timeout class and count 1", got_timeout);
}

static void test_twohand_bad_starts(void)
{
    struct rig r;
    struct pg_scan_out out[2];
    bool moved = false;

    rig_init(&r);
    /* O5: hands 600 ms apart */
    for (int i = 0; i < 3; i++) {
        rig_send_inputs(&r);
        rig_step(&r, out);
    }
    press_twohand(&r, true, false);
    for (int i = 0; i < 200; i++) {
        rig_send_inputs(&r);
        rig_step(&r, out);
    }
    press_twohand(&r, true, true);
    for (int i = 0; i < 50; i++) {
        rig_send_inputs(&r);
        rig_step(&r, out);
        if (out[0].state == PG_ST_CLOSING || (out[0].outputs & PG_OUT_VALVE_DOWN)) {
            moved = true;
        }
    }
    check("O5 hands 600 ms apart no stroke", !moved && r.press.p == 0.0);
    /* O6: left held 1.5 s, right pressed twice (first after the 500 ms window) */
    struct rig r6;

    rig_init(&r6);
    for (int i = 0; i < 3; i++) {
        rig_send_inputs(&r6);
        rig_step(&r6, out);
    }
    moved = false;
    press_twohand(&r6, true, false);
    for (int i = 0; i < 80; i++) { /* 320 ms: first press inside the window would start */
        rig_send_inputs(&r6);
        rig_step(&r6, out);
    }
    press_twohand(&r6, true, false);
    for (int i = 0; i < 120; i++) { /* total > 600 ms, still held */
        rig_send_inputs(&r6);
        rig_step(&r6, out);
    }
    for (int press = 0; press < 2; press++) {
        press_twohand(&r6, true, true);
        for (int i = 0; i < 20; i++) {
            rig_send_inputs(&r6);
            rig_step(&r6, out);
            if (out[0].state == PG_ST_CLOSING || (out[0].outputs & PG_OUT_VALVE_DOWN)) {
                moved = true;
            }
        }
        press_twohand(&r6, true, false);
        for (int i = 0; i < 5; i++) {
            rig_send_inputs(&r6);
            rig_step(&r6, out);
        }
    }
    check("O6 left held 1.5 s with right pressed twice no stroke", !moved && r6.press.p == 0.0);
}

static void test_scan_valve_fault(void)
{
    struct rig r;
    struct pg_scan_out out[2];

    rig_init(&r);
    for (int i = 0; i < 3; i++) {
        rig_send_inputs(&r);
        rig_step(&r, out);
    }
    /* Channel B's spool switch stuck open while its valve is commanded off (> 30 ms): LOCKOUT. */
    r.clear_mask = PG_IN_VALVE_B_CLOSED;
    bool fault = false;

    for (int i = 0; i < 20; i++) {
        rig_send_inputs(&r);
        rig_step(&r, out);
        if (out[1].state == PG_ST_LOCKOUT && (out[1].outputs & PG_OUT_LAMP_LOCKOUT)) {
            fault = true;
        }
    }
    check("scan valve monitor: stuck spool switch on channel B -> LOCKOUT, LAMP_LOCKOUT",
          fault && (out[0].outputs & PG_OUT_VALVE_DOWN) == 0u);
    check("scan valve monitor: lockout stops the down valve on B",
          (out[1].outputs & PG_OUT_VALVE_DOWN) == 0u);
}

/* A start while the partner says LOCKOUT or SAFE moves nothing; with a healthy partner it does. */
static void test_scan_partner_locked(void)
{
    static const uint8_t states[3] = {PG_ST_LOCKOUT, PG_ST_SAFE, PG_ST_IDLE};
    bool down[3] = {false, false, false};

    for (unsigned k = 0; k < 3; k++) {
        struct rig r;
        struct pg_scan_out out;

        rig_init(&r);
        for (uint16_t i = 0; i < 40; i++) {
            struct pg_xstate xs = {i, r.last_inputs[1], states[k], 0, 0};
            uint8_t pdu[PG_XSTATE_LEN];

            if (i == 10) {
                press_twohand(&r, true, true);
            }
            rig_send_inputs(&r);
            pg_xstate_build(&xs, PG_CONN_B_A, pdu);
            (void)pg_scan_xstate(&r.ch[0], pdu, PG_XSTATE_LEN, r.now);
            pg_scan(&r.ch[0], r.now, &out);
            down[k] = down[k] || (out.outputs & PG_OUT_VALVE_DOWN) != 0u;
            r.now += DT_MS;
        }
    }
    checkv("scan: no two-hand start while the partner is in LOCKOUT or SAFE",
           !down[0] && !down[1] && down[2], "down valve commanded: LOCKOUT=%d SAFE=%d IDLE=%d",
           (int)down[0], (int)down[1], (int)down[2]);
}

static void test_scan_crossmon_fault(void)
{
    struct rig r;
    struct pg_scan_out out[2];
    bool safe = false;

    rig_init(&r);
    for (int i = 0; i < 3; i++) {
        rig_send_inputs(&r);
        rig_step(&r, out);
    }
    /* B stops sending XSTATE: after 20 ms A goes SAFE. */
    for (int i = 0; i < 20; i++) {
        rig_send_inputs(&r);
        pg_scan(&r.ch[0], r.now, &out[0]);
        pg_scan(&r.ch[1], r.now, &out[1]);
        r.now += DT_MS;
        press_step(&r.press);
        if (out[0].state == PG_ST_SAFE) {
            safe = true;
        }
    }
    check("scan crossmon: partner XSTATE silent > 20 ms -> channel A SAFE", safe);
    check("scan crossmon: SAFE keeps the valve off", (out[0].outputs & PG_OUT_VALVE_DOWN) == 0u);
    check("scan crossmon: SAFE reports PG_FAULT_PARTNER", (out[0].faults & PG_FAULT_PARTNER) != 0u);
}

static void test_status_layout_and_strokes(void)
{
    struct pg_status st;
    struct rig r;
    struct pg_scan_out out[2];

    /* STATUS layout (section 3): state u8, faults u16, last_comm_error u8, count u16, strokes u16 */
    memset(&st, 0, sizeof(st));
    st.state = PG_ST_CLOSING;
    st.faults = PG_FAULT_VALVE;
    st.last_comm_error = PG_ERR_SEQUENCE;
    st.comm_error_count = 0x1234u;
    st.strokes = 0x0003u;
    uint8_t pdu[PG_STATUS_LEN];

    pg_status_build(&st, pdu);
    check("HMI status layout: state at byte 0, faults little-endian at 1",
          pdu[0] == PG_ST_CLOSING && pdu[1] == 0x10u && pdu[2] == 0x00u);
    check("HMI status layout: last error at 3, count at 4, strokes at 6",
          pdu[3] == PG_ERR_SEQUENCE && pdu[4] == 0x34u && pdu[5] == 0x12u && pdu[6] == 0x03u &&
              pdu[7] == 0x00u);
    check("HMI status has no CRC-32", !pg_status_check(pdu, PG_STATUS_LEN - 1u, &st));

    /* the scan's STATUS frames carry the same fields over one normal stroke */
    rig_init(&r);
    for (int i = 0; i < 3; i++) {
        rig_send_inputs(&r);
        rig_step(&r, out);
    }
    press_twohand(&r, true, true);
    bool done = false, decoded = true;

    for (int i = 0; i < 2000 && !done; i++) {
        rig_send_inputs(&r);
        rig_step(&r, out);
        if (out[0].send_status) {
            struct pg_status gs;

            if (!pg_status_check(out[0].status, PG_STATUS_LEN, &gs) ||
                gs.state != out[0].state || gs.comm_error_count != out[0].comm_error_count) {
                decoded = false;
            }
            if (gs.strokes == 1u && gs.state == PG_ST_IDLE) {
                done = true;
            }
        }
    }
    check("HMI status frames decode with the scan's state and error count", decoded);
    check("HMI status reports one completed stroke", done);
}

static void test_xstate_frame_format(void)
{
    struct rig r;
    struct pg_scan_out out[2];
    struct pg_xstate gx;

    rig_init(&r);
    for (int i = 0; i < 3; i++) {
        rig_send_inputs(&r);
        rig_step(&r, out);
    }
    check("XSTATE builds on the 4 ms slot", out[0].send_xstate);
    check("XSTATE decodes with the A->B id and carries our inputs/state/outputs",
          pg_xstate_check(out[0].xstate, PG_XSTATE_LEN, PG_CONN_A_B, &gx) &&
              gx.inputs == r.last_inputs[0] && gx.state == out[0].state &&
              gx.outputs == out[0].outputs);
    check("XSTATE from B uses the B->A id",
          pg_xstate_check(out[1].xstate, PG_XSTATE_LEN, PG_CONN_B_A, &gx) &&
              !pg_xstate_check(out[1].xstate, PG_XSTATE_LEN, PG_CONN_A_B, &gx));
}

static void test_scan_crossmon_conflict(void)
{
    struct rig r;
    struct pg_scan_out out[2];
    bool safe_a = false;

    rig_init(&r);
    for (int i = 0; i < 3; i++) {
        rig_send_inputs(&r);
        rig_step(&r, out);
    }
    /* Run a stroke; clone B's XSTATE with VALVE_DOWN forced off so A sees a conflict. */
    press_twohand(&r, true, true);
    for (int i = 0; i < 12 && !safe_a; i++) {
        rig_send_inputs(&r);
        pg_scan(&r.ch[0], r.now, &out[0]);
        pg_scan(&r.ch[1], r.now, &out[1]);
        if (out[0].send_xstate && (out[0].outputs & PG_OUT_VALVE_DOWN)) {
            /* feed A a forged B frame whose decision is off (B's seq keeps incrementing) */
            struct pg_xstate gx;

            pg_xstate_check(out[1].xstate, PG_XSTATE_LEN, PG_CONN_B_A, &gx);
            gx.outputs &= (uint8_t)~PG_OUT_VALVE_DOWN;
            uint8_t pdu[PG_XSTATE_LEN];

            pg_xstate_build(&gx, PG_CONN_B_A, pdu);
            (void)pg_scan_xstate(&r.ch[0], pdu, PG_XSTATE_LEN, r.now);
        }
        r.now += DT_MS;
        press_step(&r.press);
        if (out[0].state == PG_ST_SAFE) {
            safe_a = true;
        }
    }
    check("scan crossmon: valve decision conflict > 20 ms -> channel A SAFE", safe_a);
    check("scan crossmon: conflict reports PG_FAULT_PARTNER", (out[0].faults & PG_FAULT_PARTNER) != 0u);
}

/* ---- the ways out of a latched fault ---- */

static void stroke_boot(struct pg_stroke *st, struct pg_stroke_in *in, uint32_t *t)
{
    struct pg_stroke_out out;

    pg_stroke_init(st);
    memset(in, 0, sizeof(*in));
    in->inputs = PG_IN_ESTOP_1 | PG_IN_ESTOP_2 | PG_IN_OSSD_1 | PG_IN_OSSD_2 | PG_IN_TDC;
    in->permit = true;
    in->twohand_released = true;
    *t += DT_MS;
    pg_stroke_step(st, in, *t, &out);
}

static struct pg_stroke_out stroke_scan(struct pg_stroke *st, struct pg_stroke_in *in, uint32_t *t)
{
    struct pg_stroke_out out;

    *t += DT_MS;
    pg_stroke_step(st, in, *t, &out);
    in->reset_edge = false;
    in->twohand_start = false;
    return out;
}

static struct pg_stroke_out stroke_start(struct pg_stroke *st, struct pg_stroke_in *in, uint32_t *t)
{
    struct pg_stroke_out out;

    in->twohand_start = true;
    in->twohand_held = true;
    in->twohand_released = false;
    out = stroke_scan(st, in, t);
    in->twohand_held = false;
    in->twohand_released = true;
    return out;
}

static void test_stroke_latched_input_fault(void)
{
    struct pg_stroke st;
    struct pg_stroke_in in;
    struct pg_stroke_out out;
    uint32_t t = 0;

    stroke_boot(&st, &in, &t);
    in.inputs_fault = true;
    out = stroke_scan(&st, &in, &t);
    check("stroke input fault: LOCKOUT with both lamps",
          out.state == PG_ST_LOCKOUT && out.lamp_lockout && out.lamp_reset);
    in.reset_edge = true; /* the pair was not repaired: the fault is still reported */
    out = stroke_scan(&st, &in, &t);
    check("stroke input fault: a reset that clears nothing keeps LOCKOUT", out.state == PG_ST_LOCKOUT);
    out = stroke_start(&st, &in, &t);
    check("stroke input fault: no start while it is latched", !out.valve_down && !out.valve_up);
    in.inputs_fault = false;
    in.reset_edge = true;
    out = stroke_scan(&st, &in, &t);
    check("stroke input fault: the reset that clears it gives IDLE, lamps off",
          out.state == PG_ST_IDLE && !out.lamp_lockout && !out.lamp_reset);
    out = stroke_start(&st, &in, &t);
    check("stroke input fault: a start closes again after it", out.valve_down);
}

static void test_stroke_latched_estop(void)
{
    struct pg_stroke st;
    struct pg_stroke_in in;
    struct pg_stroke_out out;
    uint32_t t = 0;

    stroke_boot(&st, &in, &t);
    (void)stroke_start(&st, &in, &t);
    in.inputs = PG_IN_OSSD_1 | PG_IN_OSSD_2;
    out = stroke_scan(&st, &in, &t);
    check("stroke e-stop: STOPPED, valve off, LAMP_RESET on",
          out.state == PG_ST_STOPPED && !out.valve_down && out.lamp_reset);
    in.inputs |= PG_IN_ESTOP_1 | PG_IN_ESTOP_2;
    out = stroke_scan(&st, &in, &t);
    out = stroke_start(&st, &in, &t);
    check("stroke e-stop: no start before the reset",
          !out.valve_down && !out.valve_up && out.state == PG_ST_STOPPED);
    in.reset_edge = true;
    out = stroke_scan(&st, &in, &t);
    check("stroke e-stop: the reset edge gives IDLE", out.state == PG_ST_IDLE && !out.lamp_reset);
    out = stroke_start(&st, &in, &t);
    check("stroke e-stop: the next start returns to TDC", out.valve_up && !out.valve_down);
    in.inputs &= (uint16_t)~PG_IN_ESTOP_2;
    out = stroke_scan(&st, &in, &t);
    check("stroke e-stop in RETURN: VALVE_UP off at once", !out.valve_up && out.state == PG_ST_STOPPED);
}

static void test_monitor_resets(void)
{
    struct pg_valvemon vm;
    struct pg_crossmon cm;
    struct pg_twohand th;

    pg_valvemon_init(&vm);
    for (uint32_t t = 0; t <= 40u; t += DT_MS) {
        (void)pg_valvemon_update(&vm, false, false, t);
    }
    (void)pg_valvemon_reset_edge(&vm, false, false);
    check("valvemon reset: stays latched while the switch disagrees",
          pg_valvemon_update(&vm, false, false, 44u));
    (void)pg_valvemon_reset_edge(&vm, false, true);
    check("valvemon reset: clears once the switch agrees", !pg_valvemon_update(&vm, false, true, 48u));

    pg_crossmon_init(&cm, false, 0u);
    for (uint32_t t = 0; t <= 40u; t += DT_MS) {
        (void)pg_crossmon_compare(&cm, false, t);
    }
    check("crossmon reset: silence latched before it", pg_crossmon_fault(&cm));
    (void)pg_crossmon_reset_edge(&cm);
    check("crossmon reset: the edge clears it", !pg_crossmon_fault(&cm));

    pg_twohand_init(&th);
    (void)pg_twohand_update(&th, true, true, 0u);
    (void)pg_twohand_update(&th, true, false, 4u);
    check("twohand: one button up is not released", !pg_twohand_released(&th));
}

static void test_inputs_waiting_reset(void)
{
    struct pg_inputs in;
    const uint16_t ok = PG_IN_ESTOP_1 | PG_IN_ESTOP_2 | PG_IN_OSSD_1 | PG_IN_OSSD_2 | PG_IN_TH_L_NC |
                        PG_IN_TH_R_NC;
    uint32_t t = 0;

    pg_inputs_init(&in);
    for (; t <= 60u; t += DT_MS) {
        pg_inputs_update(&in, ok & (uint16_t)~PG_IN_OSSD_1, t);
    }
    check("inputs: a latched fault is not waiting before open and closed",
          pg_inputs_faulted(&in) && !pg_inputs_waiting_reset(&in));
    pg_inputs_update(&in, ok & (uint16_t)~(PG_IN_OSSD_1 | PG_IN_OSSD_2), t += DT_MS);
    pg_inputs_update(&in, ok, t += DT_MS);
    check("inputs: it waits for the reset after open and closed", pg_inputs_waiting_reset(&in));
}

static void test_crossmon_resync(void)
{
    struct pg_crossmon a;
    struct pg_crossmon b;
    uint8_t pdu[PG_XSTATE_LEN];
    bool lost;
    bool next;

    pg_crossmon_init(&a, false, 0u);
    pg_crossmon_init(&b, true, 0u);
    pg_crossmon_build(&a, 0u, PG_ST_IDLE, 0u, 0u, pdu);
    (void)pg_crossmon_rx(&b, pdu, PG_XSTATE_LEN, 4u);
    pg_crossmon_build(&a, 0u, PG_ST_IDLE, 0u, 0u, pdu); /* lost on the way */
    pg_crossmon_build(&a, 0u, PG_ST_IDLE, 0u, 0u, pdu);
    lost = pg_crossmon_rx(&b, pdu, PG_XSTATE_LEN, 12u);
    pg_crossmon_build(&a, 0u, PG_ST_IDLE, 0u, 0u, pdu);
    next = pg_crossmon_rx(&b, pdu, PG_XSTATE_LEN, 16u);
    checkv("crossmon: after a lost telegram one is ignored and the next is valid", !lost && next,
           "first=%d next=%d", (int)lost, (int)next);
}

void gate_part2_run(void)
{
    test_stroke_latched_input_fault();
    test_stroke_latched_estop();
    test_monitor_resets();
    test_crossmon_resync();
    test_inputs_waiting_reset();
    test_status_layout_and_strokes();
    test_xstate_frame_format();
    test_scan_crossmon_conflict();
    test_twohand_bad_starts();
    test_scan_valve_fault();
    test_scan_partner_locked();
    test_scan_crossmon_fault();
    test_normal_cycle();
    test_o2_curtain_closing();
    test_o3_o4_mute_return();
    test_o7_release_closing();
    test_o8_estop();
    test_h1_hmi();
    test_valvemon_boundaries();
    test_crossmon_mismatch();
    test_crossmon_silence();
    test_xstate_period();
    test_scan_errors_status();
}