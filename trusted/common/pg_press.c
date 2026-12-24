#include "pg_press.h"

/* Step of the physics in the spec's units: at v mm/s the ram moves v * PG_STEP_US / PG_US_PER_S mm
 * in a step. */
#define MM_PER_US (1.0 / PG_US_PER_S)
#define DOWN_OFF 2u /* index of an open down valve in the enable test below */

static void valve_due(struct pg_valve *valve, uint32_t dt_us)
{
    if (valve->in_transit) {
        valve->transit_us += dt_us;
    }
}

/* Moves the spool once the dead time of the command is over. A coil that is not energised needs
 * its full opening time, one that already is reacts at once: a telegram with a jittery stamp must
 * not stretch an opening the plant had stepped. Returns "the spool changed". */
static bool valve_settle(struct pg_valve *valve)
{
    uint8_t want = valve->cmd;
    uint32_t dead_us = want != 0u ? (valve->used ? PG_VALVE_FLASH_US : PG_VALVE_OPEN_US) : PG_VALVE_CLOSE_US;

    if (!valve->in_transit || valve->transit_us <= dead_us) {
        return false;
    }
    valve->spool = want;
    valve->used = true;
    valve->in_transit = false;
    return true;
}

static double approach(double v, double target, double max_dv)
{
    if (v < target) {
        return v + max_dv < target ? v + max_dv : target;
    }
    return v - max_dv > target ? v - max_dv : target;
}

void pg_press_init(struct pg_press *pr)
{
    *pr = (struct pg_press){0};
    pr->curtain.ossd = 3u;
    /* both spools start closed, so both switches are on from the first sample */
    pr->spool_bits = PG_IN_VALVE_A_CLOSED | PG_IN_VALVE_B_CLOSED;
    pr->spool_us[0] = PG_SPOOL_US;
    pr->spool_us[1] = PG_SPOOL_US;
}

static void valve_cmd(struct pg_valve *valve, bool on)
{
    uint8_t want = on ? 1u : 0u;

    if (valve->cmd == want) {
        return;
    }
    valve->cmd = want;
    valve->in_transit = true;
    valve->transit_us = 0u;
}

void pg_press_down_cmd(struct pg_press *pr, unsigned ch, bool on)
{
    valve_cmd(&pr->down[ch], on);
}

void pg_press_up_cmd(struct pg_press *pr, bool on)
{
    valve_cmd(&pr->up, on);
}

uint8_t pg_press_spool(const struct pg_press *pr, unsigned ch)
{
    return pr->down[ch].spool;
}

uint16_t pg_press_valve_closed(const struct pg_press *pr, unsigned ch)
{
    if (pr->stuck_open[ch]) {
        return 0u;
    }
    if (pr->down[ch].spool != 0u || pr->spool_us[ch] < PG_SPOOL_US) {
        return 0u;
    }
    return ch == 0u ? PG_IN_VALVE_A_CLOSED : PG_IN_VALVE_B_CLOSED;
}

void pg_press_set_stuck_open(struct pg_press *pr, unsigned ch, bool stuck)
{
    if (ch < 2u) {
        pr->stuck_open[ch] = stuck;
    }
}

void pg_press_curtain(struct pg_press *pr, bool broken)
{
    /* A steady broken beam must not restart the 8 ms response timer every millisecond. */
    bool was_broken = pr->curtain.broken;

    pr->curtain.broken = broken;
    if (broken && !was_broken && pr->curtain.ossd != 0u) {
        pr->curtain.responding = true;
        pr->curtain.response_us = 0;
    }
}

void pg_press_step(struct pg_press *pr)
{
    const uint32_t dt = PG_STEP_US;
    const double dt_s = (double)dt / PG_US_PER_S;
    const double max_dv = PG_ACCEL_MM_S2 * dt_s;


    /* The curtain's OSSDs fall PG_OSSD_US after a break and come back only after the beam has been
     * clear for as long again. */
    if (pr->curtain.broken && pr->curtain.ossd != 0u) {
        pr->curtain.response_us += dt;
        if (pr->curtain.response_us >= PG_OSSD_US) {
            pr->curtain.ossd = 0u;
            pr->curtain.responding = false;
        }
    } else if (!pr->curtain.broken) {
        pr->curtain.responding = true;
        if (pr->curtain.response_us >= PG_OSSD_US) {
            pr->curtain.ossd = 3u;
            pr->curtain.responding = false;
        } else if (pr->curtain.response_us > 0u) {
            pr->curtain.response_us += dt;
        }
    }

    valve_due(&pr->down[0], dt);
    valve_due(&pr->down[1], dt);
    valve_due(&pr->up, dt);
    for (unsigned ch = 0; ch < 2u; ch++) {
        /* The 2 ms bounce-free delay restarts with every spool change of this valve, so a brief
         * change cannot put its own switch back before the delay is over. */
        if (valve_settle(&pr->down[ch])) {
            pr->spool_us[ch] = dt; /* the change itself is the first millisecond of the delay */
        } else if (pr->spool_us[ch] > 0u) {
            pr->spool_us[ch] += dt;
        }
    }
    (void)valve_settle(&pr->up);
    pr->spool_bits = 0u;

    if (pg_press_valve_closed(pr, 0u) != 0u) {
        pr->spool_bits |= PG_IN_VALVE_A_CLOSED;
    }
    if (pg_press_valve_closed(pr, 1u) != 0u) {
        pr->spool_bits |= PG_IN_VALVE_B_CLOSED;
    }

    /* The two down valves sit in series: the ram closes only while both are open, so either
     * channel alone stops it (1oo2). A's up valve moves the ram only while that path is shut, and
     * never pulls it past the top. */
    const bool down = pr->down[0].spool != 0u && pr->down[1].spool != 0u;
    double target = 0.0;

    if (down) {
        target = PG_TRAVEL_MM - pr->p > PG_MUTE_GAP_MM + PG_BRAKE_MM ? PG_DOWN_MM_S : PG_SLOW_MM_S;
    } else if (pr->up.spool != 0u && pr->p > 0.0) {
        target = -PG_UP_MM_S;
    }
    double v_old = pr->v;

    pr->v = approach(pr->v, target, max_dv);
    /* Midpoint of the step's velocity: exact for the constant acceleration of velocity limiting. */
    pr->p += (v_old + pr->v) * 0.5 * PG_STEP_US * MM_PER_US;
    if (pr->p < 0.0) {
        pr->p = 0.0;
        pr->v = pr->v < 0.0 ? 0.0 : pr->v;
    }
    if (pr->p > PG_TRAVEL_MM) {
        pr->p = PG_TRAVEL_MM;
        pr->v = pr->v > 0.0 ? 0.0 : pr->v;
    }
    pr->bdc_us = pr->p >= PG_BDC_MM && pr->v == 0.0 ? pr->bdc_us + dt : 0u;
}

uint16_t pg_press_inputs(const struct pg_press *pr, const struct pg_contacts *c)
{
    uint16_t w = 0u;

    if (c->estop[0]) {
        w |= PG_IN_ESTOP_1;
    }
    if (c->estop[1]) {
        w |= PG_IN_ESTOP_2;
    }
    /* The OSSDs are the curtain's own outputs: a contact cannot keep them on. */
    w |= (uint16_t)(pr->curtain.ossd & 3u) * (PG_IN_OSSD_1 / 1u);
    if (c->hand_no[0]) {
        w |= PG_IN_TH_L_NO;
    }
    if (c->hand_nc[0]) {
        w |= PG_IN_TH_L_NC;
    }
    if (c->hand_no[1]) {
        w |= PG_IN_TH_R_NO;
    }
    if (c->hand_nc[1]) {
        w |= PG_IN_TH_R_NC;
    }
    if (c->reset) {
        w |= PG_IN_RESET;
    }
    w |= pr->spool_bits;
    if (pr->p < PG_TDC_MM) {
        w |= PG_IN_TDC;
    }
    if (PG_TRAVEL_MM - pr->p <= PG_MUTE_GAP_MM) {
        w |= PG_IN_MUTE_ZONE;
    }
    if (pr->p >= PG_BDC_MM) {
        w |= PG_IN_BDC;
    }
    return w;
}