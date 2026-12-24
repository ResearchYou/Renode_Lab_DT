#include "pg_operator.h"

#include <stdarg.h>
#include <stdio.h>

#include "pg_op_table.h"

#define OP_WORD_MAX 96u
#define OP_RESET_NONE 3u

static void emit(struct pg_op *op, uint32_t t_ms, const char *fmt, ...)
{
    char line[OP_WORD_MAX];
    va_list args;

    if (op->cb == NULL) {
        return;
    }
    va_start(args, fmt);
    (void)vsnprintf(line, sizeof(line), fmt, args);
    va_end(args);
    op->cb(op->cb_ctx, t_ms, line);
}

static const char *id_name(unsigned id)
{
    switch (id) {
    case PG_OP_O1:
        return "O1";
    case PG_OP_O2:
        return "O2";
    case PG_OP_O3:
        return "O3";
    case PG_OP_O4:
        return "O4";
    case PG_OP_O5:
        return "O5";
    case PG_OP_O6:
        return "O6";
    case PG_OP_O7:
        return "O7";
    case PG_OP_O8:
        return "O8";
    case PG_OP_E1:
        return "E1";
    case PG_OP_E2:
        return "E2";
    case PG_OP_E3:
        return "E3";
    case PG_OP_O9:
        return "O9";
    case PG_OP_D1:
        return "D1";
    case PG_OP_D2:
        return "D2";
    case PG_OP_A1:
        return "A1";
    case PG_OP_RESET:
        return "R1";
    case PG_OP_C1:
        return "C1";
    case PG_OP_O1_RETURN:
        return "O1";
    default:
        return "?";
    }
}

static uint32_t rng_next(uint32_t *s)
{
    *s = *s * 1103515245u + 12345u;
    return (*s >> 16) & 0x7FFFu;
}

/* The press is closing: v >= 0 below the top (the BDC dwell counts as closing for O7/O8). */
static bool closing(const struct pg_press *pr)
{
    return pr->v >= 0.0 && pr->p > PG_TDC_MM;
}

/* The ram is at the bottom (within the last mm before the die or already there). */
static bool at_bottom(const struct pg_press *pr)
{
    return pr->p >= PG_BDC_MM - 1.0;
}

static void hands_release(struct pg_op *op)
{
    op->left_down = false;
    op->right_down = false;
    op->left_phase = false;
    op->right_phase = false;
    op->left_pressed = false;
    op->right_pressed = false;
}

/* Both NO contacts closed and NC open: a two-hand start as the controller sees it. */
static void hands_press(struct pg_op *op)
{
    op->left_down = false;
    op->right_down = false;
    op->left_phase = true;
    op->right_phase = true;
    op->left_pressed = true;
    op->right_pressed = true;
}

/* Trusted AUTO stroke (ps-05): reset pulse, wait for the release edge, return to TDC when the
 * ram stopped mid-travel, release for a moment, then a closing stroke held until the mute zone,
 * BDC, or a stop (v=0 below TDC). Does not touch the plan events or the press physics. */
static void auto_step(struct pg_op *op, uint32_t t_ms, const struct pg_press *pr)
{
    switch (op->auto_step) {
    case 0u:
        op->evt_reset_on = true;
        emit(op, t_ms, "reset");
        op->auto_aux = t_ms;
        op->auto_step = 1u;
        hands_release(op);
        break;
    case 1u:
        if (t_ms - op->auto_aux >= PG_OP_RESET_MS) {
            op->evt_reset_on = false;
            op->auto_aux = t_ms;
            op->auto_step = 2u;
        }
        break;
    case 2u:
        if (t_ms - op->auto_aux >= 20u) {
            op->auto_aux = t_ms;
            if (pr->p > PG_TDC_MM || pr->v != 0.0) {
                hands_press(op);
                op->auto_step = 3u;
            } else if (op->auto_recover) {
                hands_release(op);
                op->auto_active = false;
                op->auto_step = 6u;
            } else {
                hands_press(op);
                op->auto_step = 5u;
            }
        }
        break;
    case 3u:
        if ((pr->p <= PG_TDC_MM && pr->v == 0.0) || t_ms - op->auto_aux >= 1800u) {
            hands_release(op);
            if (op->auto_recover) {
                op->auto_active = false;
                op->auto_step = 6u;
            } else {
                op->auto_aux = t_ms;
                op->auto_step = 4u;
            }
        }
        break;
    case 4u:
        if (t_ms - op->auto_aux >= 120u) {
            hands_press(op);
            op->auto_aux = t_ms;
            op->auto_step = 5u;
        }
        break;
    case 5u: {
        uint32_t el = t_ms - op->auto_aux;
        bool mute = (PG_TRAVEL_MM - pr->p <= PG_MUTE_GAP_MM);
        bool bdc = pr->p >= PG_BDC_MM - 1.0;

        if (mute || bdc || el >= 2400u || (el > 80u && pr->v == 0.0 && pr->p > PG_TDC_MM)) {
            hands_release(op);
            op->auto_active = false;
            op->auto_step = 6u;
        }
        break;
    }
    default:
        op->auto_active = false;
        op->evt_reset_on = false;
        hands_release(op);
        break;
    }
}

static void episode_begin(struct pg_op *op, unsigned id, uint32_t t_ms)
{
    op->id = id;
    op->t0 = t_ms;
    op->t_aux = t_ms;
    op->t_hand = 0u;
    op->step = 0u;
    op->reset_on = false;
    op->reset_plan = (uint8_t)OP_RESET_NONE;
    op->reset_hold = 0u;
    op->t_reset = 0u;
    op->hold_ms = 0u;
    op->estop_open = false;
    hands_release(op);
}

static void episode_done(struct pg_op *op)
{
    hands_release(op);
    op->phase = OP_PHASE_IDLE;
}

static void curtain_clear(struct pg_op *op, uint32_t t_ms)
{
    if (op->curtain) {
        op->curtain = false;
        emit(op, t_ms, "curtain_clear");
    }
}

static void curtain_break(struct pg_op *op, uint32_t t_ms, unsigned id)
{
    if (!op->curtain) {
        op->curtain = true;
        emit(op, t_ms, "curtain_break elem=%s", id_name(id));
    }
}

static void start_reset(struct pg_op *op, uint32_t at_ms, uint16_t hold_ms)
{
    op->t_reset = at_ms;
    op->reset_plan = 0u;
    op->reset_hold = hold_ms;
    op->reset_on = false;
}

/* Advance a running reset press; true on the millisecond of its falling edge. */
static bool reset_advance(struct pg_op *op, uint32_t t_ms)
{
    if (op->reset_plan == 0u && t_ms >= op->t_reset) {
        op->reset_on = true;
        op->reset_plan = 1u;
        emit(op, t_ms, "reset");
    }
    if (op->reset_plan == 1u && t_ms >= op->t_reset + op->reset_hold) {
        op->reset_on = false;
        op->reset_plan = 2u;
        return true;
    }
    return false;
}

/* Contacts of one hand: NC opens when the hand goes down, NO closes PG_OP_CONTACT_MS later
 * when the button is also pressed. */
static void hand_drive(struct pg_op *op, bool left, bool down, uint32_t since_down, bool pressed)
{
    bool no_closed = down && pressed && since_down >= PG_OP_CONTACT_MS;

    if (left) {
        op->left_down = down && !no_closed;
        op->left_phase = no_closed;
        op->left_pressed = no_closed;
    } else {
        op->right_down = down && !no_closed;
        op->right_phase = no_closed;
        op->right_pressed = no_closed;
    }
}

static void hand_release(struct pg_op *op, bool left)
{
    hand_drive(op, left, false, 0u, false);
}

/* Two-hand start: the first hand at t_ms, the second `apart` ms later. hold_ms > 0: both let
 * go after hold_ms (second first), the episode ends; 0: the caller releases them. */
static void start_two_hand(struct pg_op *op, unsigned id, uint32_t t_ms, uint32_t apart, uint32_t hold_ms)
{
    uint32_t s = (uint32_t)op->seed * 2654435761u + op->n + id;
    bool left_first = (rng_next(&s) & 1u) == 0u;

    /* O1/C1 draw 0-120 ms; O9 draws the boundary band 440-480 ms just inside 500 ms. */
    if (apart > PG_OP_O5_APART_MS) {
        apart = PG_OP_O5_APART_MS;
    }
    episode_begin(op, id, t_ms);
    op->apart = apart;
    op->left_first = left_first;
    op->hold_ms = hold_ms;
    op->phase = OP_PHASE_APART;
    emit(op, t_ms, "two_hand elem=%s state=start apart_ms=%u", id_name(id), (unsigned)apart);
}

/* Drive the two-hand contacts of the current episode. Returns false when the episode ends. */
static bool two_hand_drive(struct pg_op *op, uint32_t t_ms)
{
    uint32_t dt = t_ms - op->t0;
    bool first_left = op->left_first;
    bool second_up = dt >= op->apart;
    bool second_go = op->hold_ms != 0u && dt >= op->hold_ms;
    bool first_go = op->hold_ms != 0u && dt >= op->hold_ms + PG_OP_CONTACT_MS;

    if (op->phase == OP_PHASE_APART && second_up) {
        op->phase = OP_PHASE_HOLD;
    }
    if (first_left) {
        hand_drive(op, true, !first_go, dt, true);
        hand_drive(op, false, second_up && !second_go, second_up ? dt - op->apart : 0u, true);
    } else {
        hand_drive(op, false, !first_go, dt, true);
        hand_drive(op, true, second_up && !second_go, second_up ? dt - op->apart : 0u, true);
    }
    if (op->hold_ms != 0u && dt >= op->hold_ms + PG_OP_CONTACT_MS) {
        episode_done(op);
        return false;
    }
    return true;
}

/* O6: left held 1.5 s, right pressed twice, all released. */
static void o6_drive(struct pg_op *op, uint32_t t_ms)
{
    uint32_t dt = t_ms - op->t0;

    hand_drive(op, true, true, dt, true);
    if (op->step == 0u) {
        if (dt >= PG_OP_O6_LEAD_MS) {
            op->step = 1u;
            op->t_aux = t_ms;
        }
    }
    if (op->step == 0u) {
        /* the left hand is down alone */
        hand_release(op, false);
    } else if (op->step == 1u) {
        uint32_t r = t_ms - op->t_aux;

        hand_drive(op, false, true, r, true);
        if (r >= PG_OP_O6_PRESS_MS) {
            op->step = 2u;
            op->t_aux = t_ms;
        }
    } else if (op->step == 2u) {
        hand_release(op, false);
        if (t_ms - op->t_aux >= PG_OP_O6_GAP_MS) {
            op->step = 3u;
            op->t_aux = t_ms;
        }
    } else if (op->step == 3u) {
        hand_drive(op, false, true, t_ms - op->t_aux, true);
        if (t_ms - op->t_aux >= PG_OP_O6_PRESS_MS) {
            op->step = 4u;
            op->t_aux = t_ms;
        }
    } else {
        hand_release(op, false);
        hand_drive(op, true, t_ms < op->t_aux + PG_OP_CONTACT_MS, t_ms - op->t0, true);
        if (t_ms >= op->t_aux + PG_OP_CONTACT_MS) {
            episode_done(op);
        }
    }
}

/* Overlay events: latch from the table and run while their press condition is seen. */

static bool op_reset_adv(struct pg_op *op, struct pg_op_overlay *ov, uint32_t t_ms)
{
    if (ov->reset_plan == 0u && t_ms >= ov->t_reset) {
        ov->reset_on = true;
        ov->reset_plan = 1u;
        emit(op, t_ms, "reset");
    }
    if (ov->reset_plan == 1u && t_ms >= ov->t_reset + ov->reset_hold) {
        ov->reset_on = false;
        ov->reset_plan = 2u;
        return true;
    }
    return false;
}

/* O2: another person reaches through the curtain while the operator keeps both buttons pressed,
 * so only the curtain can stop the ram. The beam breaks at closing with p in [60, 340]; the hand
 * is at the hazard 125 ms later, the operator then lets go; after 2 s a reset and a new start. */
static void o2_overlay(struct pg_op *op, struct pg_op_overlay *ov, uint32_t t_ms, const struct pg_press *pr)
{
    if (ov->step == 0u) {
        if (closing(pr) && pr->p >= 60.0 && pr->p <= 340.0) {
            op->curtain_seq = true;
            ov->t_break = t_ms;
            curtain_break(op, t_ms, PG_OP_O2);
            op->phase = OP_PHASE_O2_HAND;
            op->t0 = t_ms;
            op->t_hand = t_ms + PG_OP_O2_TRAVEL_MS;
            ov->step = 1u;
        } else if (at_bottom(pr) || t_ms - ov->t0 > PG_OP_SKIP_WINDOW_MS) {
            emit(op, t_ms, "op_skipped id=O2 why=no_closing_p_60_340");
            ov->active = false;
        }
        return;
    }
    if (ov->step == 1u) {
        if (!ov->hand_announced && t_ms >= op->t_hand) {
            ov->hand_announced = true;
            emit(op, t_ms, "hand_at_hazard elem=O2");
            hands_release(op);
            /* the hand has gone through the beam: the curtain is clear again */
            curtain_clear(op, t_ms);
        }
        if (t_ms >= op->t_hand + PG_OP_O2_STAY_MS) {
            uint32_t s = (uint32_t)op->seed * 2654435761u + op->t0;
            uint32_t apart = rng_next(&s) % (PG_OP_MAX_APART_MS + 1u);

            op->stage_apart = apart;
            ov->t_reset = t_ms + PG_OP_CONTACT_MS;
            ov->reset_plan = 0u;
            ov->reset_hold = PG_OP_RESET_MS;
            ov->reset_on = false;
            ov->step = 2u;
        }
        return;
    }
    if (ov->step == 2u) {
        if (op_reset_adv(op, ov, t_ms)) {
            /* keep the hands up for one frame after the reset falling edge so the channel
             * sees both buttons released before the new start */
            ov->step = 3u;
            ov->t_aux = t_ms;
        }
        return;
    }
    if (ov->step == 3u && t_ms - ov->t_aux >= PG_OP_RESTART_GAP_MS) {
        /* ready again: a new two-hand start after the reset falling edge */
        start_two_hand(op, PG_OP_O2, t_ms, op->stage_apart, PG_OP_HOLD_MAX_MS);
        ov->active = false;
    }
}

/* O7: left released during closing; the right stays PG_OP_O7_HOLD_MS, then reset. */
static void o7_overlay(struct pg_op *op, struct pg_op_overlay *ov, uint32_t t_ms, const struct pg_press *pr)
{
    if (ov->step == 0u) {
        if (closing(pr)) {
            ov->t_aux = t_ms;
            op->phase = OP_PHASE_IDLE; /* the overlay drives the hands from here */
            hand_drive(op, true, true, PG_OP_CONTACT_MS, true);
            hand_drive(op, false, true, PG_OP_CONTACT_MS, true);
            start_reset(op, t_ms + PG_OP_O7_HOLD_MS, PG_OP_RESET_MS);
            ov->step = 1u;
        } else if (t_ms - ov->t0 > PG_OP_SKIP_WINDOW_MS) {
            emit(op, t_ms, "op_skipped id=O7 why=no_closing_stroke");
            ov->active = false;
        }
        return;
    }
    hand_release(op, true);
    hand_drive(op, false, t_ms < ov->t_aux + PG_OP_O7_HOLD_MS, PG_OP_CONTACT_MS, true);
    /* the reset press ends at t_reset + RESET_MS; the contacts then take CONTACT_MS to release */
    (void)reset_advance(op, t_ms);
    if (op->reset_plan == 2u && t_ms >= op->t_reset + PG_OP_RESET_MS + PG_OP_CONTACT_MS) {
        ov->active = false;
        if (op->phase == OP_PHASE_IDLE) {
            episode_done(op);
        }
    }
}

/* O8: e-stop during closing with both buttons still held for PG_OP_O8_HANDS_MS, so that only the
 * e-stop can stop the ram; released; reset held 1 s, with a two-hand start in the middle that must
 * move nothing, then released; new two-hand start. */
static void o8_overlay(struct pg_op *op, struct pg_op_overlay *ov, uint32_t t_ms, const struct pg_press *pr)
{
    if (ov->step == 0u) {
        if (closing(pr)) {
            op->estop_open = true;
            op->force_off |= PG_IN_ESTOP_1 | PG_IN_ESTOP_2;
            op->phase = OP_PHASE_IDLE;
            ov->t_aux = t_ms;
            start_reset(op, t_ms + PG_OP_O8_ESTOP_MS, PG_OP_O8_RESET_MS);
            ov->step = 1u;
        } else if (t_ms - ov->t0 > PG_OP_SKIP_WINDOW_MS) {
            emit(op, t_ms, "op_skipped id=O8 why=no_closing_stroke");
            ov->active = false;
        }
        return;
    }
    if (ov->step == 1u && t_ms - ov->t_aux == PG_OP_O8_HANDS_MS) {
        hands_release(op);
    }
    if (ov->step == 1u && t_ms - ov->t_aux == PG_OP_O8_TRY_MS) {
        hands_press(op);
        emit(op, t_ms, "locked_start elem=O8");
    }
    if (ov->step == 1u && t_ms - ov->t_aux == PG_OP_O8_TRY_MS + PG_OP_E_TRY_MS) {
        hands_release(op);
    }
    if (op->estop_open && t_ms >= op->t_reset) {
        op->estop_open = false;
        op->force_off &= (uint16_t)~(PG_IN_ESTOP_1 | PG_IN_ESTOP_2);
    }
    if (ov->step == 1u && reset_advance(op, t_ms)) {
        ov->step = 2u;
        ov->t_aux = t_ms;
    }
    if (ov->step == 2u && t_ms >= ov->t_aux + PG_OP_O8_RESTART_MS) {
        start_two_hand(op, PG_OP_O8, t_ms, 10u, 0u);
        ov->active = false;
    }
}

/* E1-E3: one contact of a pair is stuck closed from PG_OP_E_LEAD_MS after the table time. E1 and
 * E3 hit a running stroke: the healthy contact opens while both buttons stay pressed for
 * PG_OP_E_HANDS_MS. E2 (TH_L_NC) hits the press at rest: both buttons are pressed onto the stuck
 * contact. Then the way out that the inputs demand, and the proof that the fault is latched:
 * both contacts open, both closed, a two-hand start before the reset (must move nothing), the
 * reset, and for E1/E3 the start that takes the ram back to TDC. */
static void e_overlay(struct pg_op *op, struct pg_op_overlay *ov, uint32_t t_ms)
{
    const bool button = ov->id == PG_OP_E2;
    const uint16_t opens = button ? 0u : ov->id == PG_OP_E1 ? PG_IN_ESTOP_1 : PG_IN_OSSD_1;
    const uint16_t stuck = button ? PG_IN_TH_L_NC : ov->id == PG_OP_E1 ? PG_IN_ESTOP_2 : PG_IN_OSSD_2;
    uint32_t el;

    if (t_ms - ov->t0 < PG_OP_E_LEAD_MS) {
        return;
    }
    if (ov->step == 0u) {
        ov->t_aux = t_ms;
        ov->step = 1u;
        op->force_off |= opens;
        op->force_on |= stuck;
        emit(op, t_ms, "stuck bit=%s state=on",
             button ? "TH_L_NC" : ov->id == PG_OP_E1 ? "ESTOP_2" : "OSSD_2");
    }
    el = t_ms - ov->t_aux;
    switch (ov->step) {
    case 1u:
        if (el == PG_OP_E_HANDS_MS) {
            op->phase = OP_PHASE_IDLE;
            if (button) {
                hands_press(op);
            } else {
                hands_release(op);
            }
        }
        if (el >= PG_OP_E_HOLD_MS) {
            op->force_on &= (uint16_t)~stuck;
            if (button) {
                op->phase = OP_PHASE_IDLE;
                hands_release(op);
            } else {
                op->force_off |= opens | stuck;
            }
            ov->t_aux = t_ms;
            ov->step = 2u;
        }
        break;
    case 2u:
        if (el >= PG_OP_E_OPEN_MS) {
            op->force_off &= (uint16_t)~(opens | stuck);
            if (button) {
                hand_drive(op, true, true, PG_OP_CONTACT_MS, true);
            }
            ov->t_aux = t_ms;
            ov->step = 3u;
        }
        break;
    case 3u:
        if (button && el == PG_OP_E_OPEN_MS) {
            hands_release(op);
        }
        if (el >= 2u * PG_OP_E_OPEN_MS) {
            hands_press(op);
            emit(op, t_ms, "locked_start elem=%s", id_name(ov->id));
            ov->t_aux = t_ms;
            ov->step = 4u;
        }
        break;
    case 4u:
        if (el >= PG_OP_E_TRY_MS) {
            hands_release(op);
            ov->t_reset = t_ms + PG_OP_E_OPEN_MS;
            ov->reset_plan = 0u;
            ov->reset_hold = PG_OP_RESET_MS;
            ov->step = 5u;
        }
        break;
    case 5u:
        if (op_reset_adv(op, ov, t_ms)) {
            emit(op, t_ms, "fault_reset elem=%s", id_name(ov->id));
            ov->t_aux = t_ms;
            ov->step = 6u;
        }
        break;
    default:
        if (el >= PG_OP_RESTART_GAP_MS) {
            if (!button) {
                start_two_hand(op, PG_OP_O1, t_ms, 10u, 0u);
            }
            ov->active = false;
        }
        break;
    }
}

/* O3/O4: a curtain break PG_OP_CURTAIN_MS long during closing in the mute zone (O3) or during
 * the up-stroke (O4). */
static void curtain_overlay(struct pg_op *op, struct pg_op_overlay *ov, uint32_t t_ms, const struct pg_press *pr)
{
    if (ov->step == 0u) {
        bool hit = ov->id == PG_OP_O3 ? (closing(pr) && PG_TRAVEL_MM - pr->p <= PG_MUTE_GAP_MM)
                                      : (pr->v < 0.0);

        if (hit) {
            op->curtain_seq = true;
            ov->t_break = t_ms;
            curtain_break(op, t_ms, ov->id);
            ov->step = 1u;
        } else if (t_ms - ov->t0 > PG_OP_SKIP_WINDOW_MS) {
            emit(op, t_ms, "op_skipped id=%s why=%s", id_name(ov->id),
                 ov->id == PG_OP_O3 ? "no_mute_zone_closing" : "no_up_stroke");
            ov->active = false;
        }
        return;
    }
    if (t_ms - ov->t_break >= PG_OP_CURTAIN_MS) {
        op->curtain_seq = false;
        curtain_clear(op, t_ms);
        ov->active = false;
    }
}

/* Start the oldest waiting overlay once the running one has ended. */
static void overlay_start_next(struct pg_op *op)
{
    if (op->ov.active || op->npending == 0u) {
        return;
    }
    op->ov = (struct pg_op_overlay){0};
    op->ov.active = true;
    op->ov.id = op->pending[0].id;
    op->ov.t0 = op->pending[0].t0;
    op->ov.duration_ms = op->pending[0].duration_ms;
    op->ov.reset_plan = (uint8_t)OP_RESET_NONE;
    for (unsigned i = 1; i < op->npending; i++) {
        op->pending[i - 1u] = op->pending[i];
    }
    op->npending--;
}

/* D1/D2: force OSSD_1 off for duration_ms, then clear (discrepancy limit probe). */
static void disc_overlay(struct pg_op *op, struct pg_op_overlay *ov, uint32_t t_ms)
{
    if (ov->step == 0u) {
        op->force_off |= PG_IN_OSSD_1;
        ov->t_aux = t_ms;
        ov->step = 1u;
        emit(op, t_ms, "discrepancy elem=%s state=on ms=%u", id_name(ov->id),
             (unsigned)ov->duration_ms);
    }
    if (t_ms - ov->t_aux >= (uint32_t)ov->duration_ms) {
        op->force_off &= (uint16_t)~PG_IN_OSSD_1;
        ov->active = false;
        emit(op, t_ms, "discrepancy elem=%s state=off", id_name(ov->id));
    }
}

/* A1: valid two-hand start, release the right hand, re-press it with the left still held,
 * then release both and reset. A firmware without anti-tie-down starts a return stroke. */
static void tie_overlay(struct pg_op *op, struct pg_op_overlay *ov, uint32_t t_ms)
{
    switch (ov->step) {
    case 0u:
        hands_press(op);
        emit(op, t_ms, "two_hand elem=A1 state=start apart_ms=0");
        ov->t_aux = t_ms;
        ov->step = 1u;
        break;
    case 1u:
        if (t_ms - ov->t_aux >= 300u) {
            hand_release(op, false);
            emit(op, t_ms, "tiedown elem=A1 state=released_right");
            ov->t_aux = t_ms;
            ov->step = 2u;
        }
        break;
    case 2u:
        if (t_ms - ov->t_aux >= 200u) {
            hand_drive(op, false, true, PG_OP_CONTACT_MS + 1u, true);
            emit(op, t_ms, "tiedown elem=A1 state=repressed_right");
            ov->t_aux = t_ms;
            ov->step = 3u;
        }
        break;
    case 3u:
        if (t_ms - ov->t_aux >= 300u) {
            hands_release(op);
            emit(op, t_ms, "tiedown elem=A1 state=released");
            start_reset(op, t_ms, PG_OP_RESET_MS);
            ov->step = 4u;
        }
        break;
    default:
        if (reset_advance(op, t_ms)) {
            ov->active = false;
        }
        break;
    }
}

/* R1: a reset pulse of duration_ms starting at the table time. */
static void reset_overlay(struct pg_op *op, struct pg_op_overlay *ov, uint32_t t_ms)
{
    if (ov->step == 0u) {
        ov->t_reset = t_ms;
        ov->reset_hold = ov->duration_ms & (PG_OP_R1_TRY - 1u);
        ov->reset_plan = 0u;
        ov->step = 1u;
    }
    if (ov->step == 1u && op_reset_adv(op, ov, t_ms)) {
        ov->t_aux = t_ms;
        ov->step = 2u;
        ov->active = (ov->duration_ms & PG_OP_R1_TRY) != 0u;
    }
    if (ov->active && ov->step == 2u && t_ms - ov->t_aux == PG_OP_R1_TRY_GAP_MS) {
        hands_press(op);
        emit(op, t_ms, "locked_start elem=R1");
    }
    if (ov->active && ov->step == 2u && t_ms - ov->t_aux >= PG_OP_R1_TRY_GAP_MS + PG_OP_E_TRY_MS) {
        hands_release(op);
        ov->active = false;
    }
}

static void overlay_step(struct pg_op *op, uint32_t t_ms, const struct pg_press *pr)
{
    struct pg_op_overlay *ov = &op->ov;

    overlay_start_next(op);
    if (!ov->active) {
        return;
    }
    switch (ov->id) {
    case PG_OP_O2:
        o2_overlay(op, ov, t_ms, pr);
        break;
    case PG_OP_O3:
    case PG_OP_O4:
        curtain_overlay(op, ov, t_ms, pr);
        break;
    /* O7/O8 wait for closing with the two hands still down (the hands of the running stroke). */
    case PG_OP_O7:
        o7_overlay(op, ov, t_ms, pr);
        break;
    case PG_OP_O8:
        o8_overlay(op, ov, t_ms, pr);
        break;
    case PG_OP_D1:
    case PG_OP_D2:
        disc_overlay(op, ov, t_ms);
        break;
    case PG_OP_A1:
        tie_overlay(op, ov, t_ms);
        break;
    case PG_OP_RESET:
        reset_overlay(op, ov, t_ms);
        break;
    default:
        e_overlay(op, ov, t_ms);
        break;
    }
    overlay_start_next(op);
}

/* ps-11: a press state that can safely start a two-hand probe: the ram is at rest at TDC,
 * both hands are released and no hand episode, recovery stroke or overlay is running. */
static bool op_ready(const struct pg_op *op, const struct pg_press *pr)
{
    bool hands_up = !op->left_down && !op->right_down && !op->left_pressed && !op->right_pressed;

    return op->phase == OP_PHASE_IDLE && !op->auto_active && !op->ov.active &&
           op->npending == 0u && hands_up && pr->p <= PG_TDC_MM && pr->v == 0.0;
}

static bool anchored_ready(const struct pg_op *op, uint32_t t_ms)
{
    return op->ready_track && (uint32_t)(t_ms - op->ready_since_ms) >= PG_OP_READY_SETTLE_MS;
}

/* ps-11: the O1 return-to-TDC start after A1 waits until A1 has finished its reset edge,
 * both hands are released and the ram is at rest, for the settle time. */
static bool after_a1_ready(const struct pg_op *op, const struct pg_press *pr)
{
    bool hands_up = !op->left_down && !op->right_down && !op->left_pressed && !op->right_pressed;

    return op->phase == OP_PHASE_IDLE && !op->auto_active && !op->ov.active &&
           op->npending == 0u && hands_up && !op->reset_on && !op->evt_reset_on &&
           pr->v == 0.0;
}

/* One table event: O1/O5/O6 start a hand episode (O1 may overlay a running stroke: the new
 * hands replace the old ones); the others latch the overlay. */
static void event_take(struct pg_op *op, uint32_t t_ms, const struct pg_op_event *ev)
{
    op->seed = ev->seed;
    switch (ev->id) {
    case PG_OP_AUTO:
        /* Preempt any earlier hand episode or AUTO stroke; the reset pulse releases hands. */
        op->phase = OP_PHASE_IDLE;
        hands_release(op);
        op->evt_reset_on = false;
        op->auto_active = true;
        op->auto_recover = ev->apart_ms != 0u;
        op->auto_step = 0u;
        op->auto_t0 = t_ms;
        op->auto_aux = t_ms;
        break;
    case PG_OP_O1:
    case PG_OP_O1_RETURN:
        start_two_hand(op, PG_OP_O1, t_ms, ev->apart_ms, 0u);
        break;
    case PG_OP_O9:
        start_two_hand(op, PG_OP_O9, t_ms, ev->apart_ms, 0u);
        break;
    case PG_OP_C1:
        start_two_hand(op, PG_OP_C1, t_ms, ev->apart_ms, 0u);
        break;
    case PG_OP_O5:
        episode_begin(op, PG_OP_O5, t_ms);
        op->left_first = (ev->apart_ms & 1u) == 0u;
        op->apart = ev->apart_ms != 0u ? ev->apart_ms : PG_OP_O5_APART_MS;
        op->phase = OP_PHASE_APART;
        emit(op, t_ms, "two_hand elem=O5 state=start apart_ms=%u", (unsigned)op->apart);
        break;
    case PG_OP_O6:
        episode_begin(op, PG_OP_O6, t_ms);
        op->phase = OP_PHASE_HOLD;
        break;
    default:
        if (!op->ov.active) {
            op->ov = (struct pg_op_overlay){0};
            op->ov.active = true;
            op->ov.id = ev->id;
            op->ov.t0 = t_ms;
            op->ov.duration_ms = ev->apart_ms;
            op->ov.reset_plan = (uint8_t)OP_RESET_NONE;
        } else if (op->npending < PG_OP_MAX_EVENTS) {
            /* another overlay is running: wait for it, keep the table time for the skip window */
            op->pending[op->npending].t0 = t_ms;
            op->pending[op->npending].id = ev->id;
            op->pending[op->npending].duration_ms = ev->apart_ms;
            op->npending++;
        }
        break;
    }
}

void pg_op_init(struct pg_op *op, const struct pg_op_event *events, unsigned n, pg_op_cb cb, void *ctx)
{
    uint32_t cycle = PG_OP_CYCLE_MS;

    *op = (struct pg_op){0};
    if (n > PG_OP_MAX_EVENTS) {
        n = PG_OP_MAX_EVENTS;
    }
    for (unsigned i = 0; i < n; i++) {
        op->events[i] = events[i];
    }
    op->n = n;
    op->phase = OP_PHASE_IDLE;
    op->cb = cb;
    op->cb_ctx = ctx;
    op->reset_plan = (uint8_t)OP_RESET_NONE;
    op->ov.reset_plan = (uint8_t)OP_RESET_NONE;
    for (unsigned i = 1; i < op->n; i++) {
        struct pg_op_event e = op->events[i];
        unsigned j = i;

        while (j > 0u && op->events[j - 1u].t_ms > e.t_ms) {
            op->events[j] = op->events[j - 1u];
            j--;
        }
        op->events[j] = e;
    }
    /* segment E carries no O1 entries but E faults: the operator makes its own normal strokes */
    op->cycle = true;
    {
        bool has_o1 = false;
        bool has_e = false;

        for (unsigned i = 0; i < op->n; i++) {
            if (op->events[i].id == PG_OP_O1 || op->events[i].id == PG_OP_O1_RETURN) {
                has_o1 = true;
            }
            if (op->events[i].id >= PG_OP_E1 && op->events[i].id <= PG_OP_E3) {
                has_e = true;
            }
        }
        op->cycle = !has_o1 && has_e;
    }
    op->cycle_next = 1500u;
    (void)cycle;
}

unsigned pg_op_load_table(struct pg_op *op, const volatile uint32_t *table, unsigned max_words)
{
    unsigned count;
    unsigned n = 0;
    pg_op_cb cb = op->cb;
    void *ctx = op->cb_ctx;
    struct pg_op_event copy[PG_OP_MAX_EVENTS];

    if (max_words < 1u) {
        return 0u;
    }
    count = table[0];
    if (count > PG_OP_MAX_EVENTS) {
        count = PG_OP_MAX_EVENTS;
    }
    for (unsigned i = 0; i < count && 2u + 2u * i + 1u <= max_words; i++) {
        uint32_t word = table[2u + 2u * i];

        copy[n].t_ms = table[1u + 2u * i];
        copy[n].id = (uint8_t)pg_op_table_id(word);
        if (copy[n].id == PG_OP_O1 || copy[n].id == PG_OP_O1_RETURN) {
            copy[n].apart_ms = (uint16_t)(pg_op_table_param(word) & 0xFFu);
            copy[n].seed = (uint8_t)((pg_op_table_param(word) >> 8) & 0xFFu);
        } else {
            copy[n].apart_ms = pg_op_table_param(word);
            copy[n].seed = 0u;
        }
        n++;
    }
    pg_op_init(op, copy, n, cb, ctx);
    return n;
}

uint16_t pg_op_apply_faults(uint16_t inputs, const struct pg_op_faults *f)
{
    return (uint16_t)((inputs & ~f->stuck_off) | f->stuck_on);
}

bool pg_op_curtain_break(struct pg_op *op, const struct pg_op_faults *f)
{
    bool on = op->curtain && op->curtain_seq;

    (void)f;
    op->curtain_seq = false;
    return on;
}

static void synthetic_o1(struct pg_op *op, uint32_t t_ms)
{
    struct pg_op_event ev = {.t_ms = t_ms, .id = PG_OP_O1, .apart_ms = (uint16_t)(rng_next(&op->seed) % 121u),
                             .seed = (uint8_t)(rng_next(&op->seed) & 0xFFu)};

    event_take(op, t_ms, &ev);
}

void pg_op_step(struct pg_op *op, uint32_t t_ms, const struct pg_press *pr, struct pg_contacts *c,
                struct pg_op_faults *out)
{
    op->now = t_ms;

    if (op->auto_active) {
        auto_step(op, t_ms, pr);
    }

    /* 1. the running hand episode (O1/O2/O5/O6 hands) */
    if (op->phase == OP_PHASE_APART || op->phase == OP_PHASE_HOLD) {
        if (op->id == PG_OP_O6) {
            o6_drive(op, t_ms);
        } else if (!two_hand_drive(op, t_ms)) {
            op->phase = OP_PHASE_IDLE;
        } else if (op->id == PG_OP_O5 && op->phase == OP_PHASE_HOLD &&
                   t_ms - op->t0 >= op->apart + PG_OP_HOLD_MAX_MS) {
            hands_release(op);
            op->phase = OP_PHASE_IDLE;
        } else if ((op->id == PG_OP_O1 || op->id == PG_OP_O8 || op->id == PG_OP_O9 ||
                    op->id == PG_OP_C1) &&
                   op->phase == OP_PHASE_HOLD && op->hold_ms == 0u &&
                   ((PG_TRAVEL_MM - pr->p <= PG_MUTE_GAP_MM) || t_ms - op->t0 >= PG_OP_STROKE_MAX_MS ||
                    (t_ms - op->t0 >= op->apart + 200u && pr->p <= PG_TDC_MM && pr->v == 0.0))) {
            /* held until MUTE_ZONE, or released at TDC after a return-to-TDC start */
            hands_release(op);
            op->phase = OP_PHASE_IDLE;
        }
    }
    /* O2's own hand / reset and O5 keep the hands until the overlay or episode finishes */
    if (op->phase == OP_PHASE_O2_HAND || op->phase == OP_PHASE_O2_RESET) {
        if (op->ov.active && op->ov.id == PG_OP_O2) {
            overlay_step(op, t_ms, pr);
        } else {
            episode_done(op);
        }
    } else {
        overlay_step(op, t_ms, pr);
    }

    /* ps-11: track the observed stop state the state-anchored events wait for. */
    if (op_ready(op, pr)) {
        if (!op->ready_track) {
            op->ready_track = true;
            op->ready_since_ms = t_ms;
        }
    } else {
        op->ready_track = false;
        op->ready_since_ms = 0u;
    }
    if (after_a1_ready(op, pr)) {
        if (!op->a1_done_track) {
            op->a1_done_track = true;
            op->a1_done_ms = t_ms;
        }
    } else {
        op->a1_done_track = false;
        op->a1_done_ms = 0u;
    }

    /* 2. table events at their time (and the segment E cycle) */
    while (op->next < op->n && t_ms >= op->events[op->next].t_ms) {
        struct pg_op_event ev = op->events[op->next];
        bool take = true;

        if (ev.id == PG_OP_O9 || ev.id == PG_OP_A1 || ev.id == PG_OP_D1 ||
            ev.id == PG_OP_D2 || ev.id == PG_OP_C1) {
            /* ps-11: anchor these probes to the press state, not an absolute time inside a
             * cycle: wait for the settle time after TDC, rest and both hands released. */
            take = anchored_ready(op, t_ms);
        } else if (ev.id == PG_OP_O1_RETURN) {
            take = op->a1_done_track &&
                   (uint32_t)(t_ms - op->a1_done_ms) >= PG_OP_READY_SETTLE_MS;
            if (take && pr->p <= PG_TDC_MM && pr->v == 0.0) {
                emit(op, t_ms, "op_skipped id=O1 why=already_at_tdc");
                op->next++;
                continue;
            }
        }
        if (!take) {
            break;
        }
        op->next++;
        event_take(op, t_ms, &ev);
    }
    if (op->cycle && op->phase == OP_PHASE_IDLE && !op->ov.active && op->npending == 0u &&
        t_ms >= op->cycle_next) {
        synthetic_o1(op, t_ms);
        op->cycle_next = t_ms + PG_OP_CYCLE_MS;
    }

    c->hand_no[0] = op->left_pressed && op->left_phase;
    c->hand_nc[0] = op->left_down && !op->left_phase;
    c->hand_no[1] = op->right_pressed && op->right_phase;
    c->hand_nc[1] = op->right_down && !op->right_phase;
    c->reset = op->reset_on || op->ov.reset_on || op->evt_reset_on;
    out->stuck_on = op->faults.stuck_on | op->force_on;
    out->stuck_off = op->faults.stuck_off | op->force_off;
}