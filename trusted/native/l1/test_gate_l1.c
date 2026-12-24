/* PressGuard native test gate, level 1 (ps-11): only the three modules level 1 asks for:
 * twohand.c, valvemon.c and crossmon.c. Pure C, a fake clock, gcc host build; prints
 * PASS/FAIL per check and exits 0 only when every check passes.
 */
#include <stdarg.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include "crossmon.h"
#include "pg_codec.h"
#include "pressguard.h"
#include "rpc.h"
#include "twohand.h"
#include "valvemon.h"

static int g_fail;
static int g_pass;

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

static void test_twohand(void)
{
    struct pg_twohand th;
    bool start;

    pg_twohand_init(&th);
    check("twohand initial not held", !pg_twohand_held(&th));
    pg_twohand_update(&th, true, false, 0u);
    start = pg_twohand_update(&th, true, true, 499u);
    checkv("twohand both within 499 ms starts", start && pg_twohand_held(&th),
           "start=%d started=%d held=%d need_release=%d", (int)start, (int)th.started,
           (int)pg_twohand_held(&th), (int)th.need_release);
    pg_twohand_update(&th, true, false, 520u);
    check("twohand release of either stops", !pg_twohand_held(&th));
    pg_twohand_stop(&th);

    struct pg_twohand th2;

    pg_twohand_init(&th2);
    pg_twohand_update(&th2, true, false, 0u);
    start = pg_twohand_update(&th2, true, true, 501u);
    checkv("twohand both at 501 ms does not start", !start && !pg_twohand_held(&th2),
           "start=%d started=%d activated=%d need_release=%d", (int)start, (int)th2.started,
           (int)th2.activated, (int)th2.need_release);

    struct pg_twohand th3;

    pg_twohand_init(&th3);
    start = pg_twohand_update(&th3, true, true, 1000u);
    check("twohand simultaneous press starts", start && pg_twohand_held(&th3));

    struct pg_twohand th4;

    pg_twohand_init(&th4);
    pg_twohand_update(&th4, true, true, 0u);
    pg_twohand_stop(&th4);
    start = pg_twohand_update(&th4, true, true, 10u);
    checkv("twohand tie-down no restart while both held",
           !start && !pg_twohand_held(&th4) && th4.need_release,
           "start=%d held=%d need_release=%d", (int)start, (int)pg_twohand_held(&th4),
           (int)th4.need_release);
    start = pg_twohand_update(&th4, true, false, 20u);
    check("twohand tie-down one held still no restart", !start && !pg_twohand_held(&th4));
    check("twohand: one button up is not released", !pg_twohand_released(&th4));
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

static void test_valvemon(void)
{
    struct pg_valvemon vm;
    bool f29 = false, f31 = true;

    pg_valvemon_init(&vm);
    for (uint32_t t = 0; t <= 29; t++) {
        f29 = pg_valvemon_update(&vm, true, true, t);
    }
    struct pg_valvemon vm2;

    pg_valvemon_init(&vm2);
    for (uint32_t t = 0; t <= 29; t++) {
        (void)pg_valvemon_update(&vm2, true, true, t);
    }
    f31 = pg_valvemon_update(&vm2, true, true, 31u);
    checkv("valvemon ON direction 29 ms no fault", !f29, "fault_latched=%d",
           (int)vm.fault_latched);
    checkv("valvemon ON direction 31 ms LOCKOUT", f31 && vm2.fault_latched,
           "ret=%d fault_latched=%d fault_ms=%u", (int)f31, (int)vm2.fault_latched,
           (unsigned)vm2.fault_ms);

    struct pg_valvemon vm3;
    bool g29 = false, g31 = true;

    pg_valvemon_init(&vm3);
    for (uint32_t t = 0; t <= 29; t++) {
        g29 = pg_valvemon_update(&vm3, false, false, t);
    }
    struct pg_valvemon vm4;

    pg_valvemon_init(&vm4);
    for (uint32_t t = 0; t <= 29; t++) {
        (void)pg_valvemon_update(&vm4, false, false, t);
    }
    g31 = pg_valvemon_update(&vm4, false, false, 31u);
    checkv("valvemon OFF direction 29 ms no fault", !g29, "fault_latched=%d",
           (int)vm3.fault_latched);
    checkv("valvemon OFF direction 31 ms LOCKOUT", g31 && vm4.fault_latched,
           "ret=%d fault_latched=%d fault_ms=%u", (int)g31, (int)vm4.fault_latched,
           (unsigned)vm4.fault_ms);

    struct pg_valvemon vm5;
    bool ok = true;

    pg_valvemon_init(&vm5);
    for (uint32_t t = 0; t <= 100; t++) {
        bool cmd = (t / 20u) % 2u == 0u;
        if (pg_valvemon_update(&vm5, cmd, !cmd, t)) {
            ok = false;
        }
    }
    check("valvemon switch following the command does not fault", ok);

    struct pg_valvemon vm6;

    pg_valvemon_init(&vm6);
    (void)pg_valvemon_update(&vm6, true, true, 0u);
    for (uint32_t t = 1; t <= 31; t++) {
        (void)pg_valvemon_update(&vm6, true, true, t);
    }
    check("valvemon reset edge does not clear while switch still disagrees",
          !pg_valvemon_reset_edge(&vm6, true, true) && vm6.fault_latched);
    check("valvemon reset edge clears when switch agrees",
          pg_valvemon_reset_edge(&vm6, true, false) && !vm6.fault_latched);
}

static void test_crossmon(void)
{
    struct pg_crossmon cm;
    uint8_t pdu[PG_XSTATE_LEN];
    struct pg_xstate partner = {0, 0, PG_ST_CLOSING, 0, 0};
    struct pg_xstate got;

    pg_crossmon_init(&cm, false, 0);
    pg_xstate_build(&partner, PG_CONN_B_A, pdu);
    check("crossmon rx accepts partner frame",
          pg_crossmon_rx(&cm, pdu, PG_XSTATE_LEN, 0) && !cm.partner_valve_down &&
              cm.partner_state == PG_ST_CLOSING);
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
    checkv("crossmon mismatch 19 ms: no fault", !f19, "mismatch_latched=%d conflict=%d",
           (int)cm.mismatch_latched, (int)cm.conflict);
    checkv("crossmon mismatch 21 ms: SAFE/LOCKOUT", f21,
           "mismatch_latched=%d conflict_since_ms=%u", (int)cm.mismatch_latched,
           (unsigned)cm.conflict_since_ms);

    struct pg_crossmon cs;

    pg_crossmon_init(&cs, false, 0);
    pg_xstate_build(&partner, PG_CONN_B_A, pdu);
    (void)pg_crossmon_rx(&cs, pdu, PG_XSTATE_LEN, 0);
    bool s19 = false, s21 = true;
    for (uint32_t t = 0; t <= 21; t++) {
        (void)pg_crossmon_compare(&cs, false, t);
        if (t == 19) {
            s19 = pg_crossmon_fault(&cs);
        }
        if (t == 21) {
            s21 = pg_crossmon_fault(&cs);
        }
    }
    checkv("crossmon silence 19 ms: no fault", !s19, "silence_latched=%d partner_lost=%d",
           (int)cs.silence_latched, (int)pg_crossmon_partner_lost(&cs));
    checkv("crossmon silence 21 ms: SAFE/LOCKOUT", s21 && pg_crossmon_partner_lost(&cs),
           "silence_latched=%d partner_lost=%d last_valid_ms=%u", (int)cs.silence_latched,
           (int)pg_crossmon_partner_lost(&cs), (unsigned)cs.last_valid_ms);

    check("crossmon fault clears on reset edge",
          pg_crossmon_reset_edge(&cs) && !pg_crossmon_fault(&cs));

    struct pg_crossmon cb;

    pg_crossmon_init(&cb, false, 0);
    pg_crossmon_build(&cb, 0x2A5Fu, PG_ST_CLOSING, 0x01u, PG_FAULT_COMM, pdu);
    check("crossmon build sequence 0 frame accepted on the right connection",
          pg_xstate_check(pdu, PG_XSTATE_LEN, PG_CONN_A_B, &got) && got.seq == 0u &&
              got.inputs == 0x2A5Fu && got.state == PG_ST_CLOSING && got.outputs == 0x01u &&
              got.faults == PG_FAULT_COMM);
    pg_crossmon_build(&cb, 0x2A5Fu, PG_ST_IDLE, 0x00u, 0u, pdu);
    struct pg_xstate got2;

    checkv("crossmon build increments the sequence",
           pg_xstate_check(pdu, PG_XSTATE_LEN, PG_CONN_A_B, &got2) && got2.seq == 1u,
           "seq=%u", (unsigned)got2.seq);
    struct pg_crossmon rx;

    pg_crossmon_init(&rx, false, 0);
    check("crossmon rx rejects a frame with the wrong connection id",
          !pg_crossmon_rx(&rx, pdu, PG_XSTATE_LEN, 0));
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

int main(void)
{
    test_twohand();
    test_valvemon();
    test_crossmon_resync();
    test_crossmon();
    printf("SUMMARY pass=%d fail=%d\n", g_pass, g_fail);
    return g_fail == 0 ? 0 : 1;
}