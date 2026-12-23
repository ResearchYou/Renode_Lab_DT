/* PressGuard press plant (spec section 4): ram, valves, spool switches, light curtain.
 *
 * Trusted side only. One 1 ms step of `double` arithmetic with -ffp-contract=off; the caller owns
 * the operator's contacts and builds the INPUT word from them with pg_press_inputs(), so the
 * operator script is not part of the physics.
 */
#ifndef PG_PRESS_H
#define PG_PRESS_H

#include <stdbool.h>
#include <stdint.h>

#include "pg_frame.h"

#define PG_TRAVEL_MM 400.0
#define PG_MUTE_GAP_MM 6.0
#define PG_STOP_MM 10.0 /* the braking distance from PG_DOWN_MM_S in the stopping curve */
#define PG_TDC_MM 1.0
/* The BDC switch is the die: the slow 10 mm/s mute zone runs until the metal touches. */
#define PG_BDC_MARGIN_MM 0.0
#define PG_BDC_MM (PG_TRAVEL_MM - PG_BDC_MARGIN_MM)
/* Distance covered slowing from PG_DOWN_MM_S to PG_SLOW_MM_S at PG_ACCEL_MM_S2: the fast target
 * ends this early so the ram crosses the mute zone itself at PG_SLOW_MM_S. The target is sampled
 * at the start of each 1 ms step, so the step that crosses the threshold still runs at the fast
 * speed (0.25 mm); add that step so the braking ends at PG_MUTE_GAP_MM. */
#define PG_BRAKE_MM ((PG_DOWN_MM_S * PG_DOWN_MM_S - PG_SLOW_MM_S * PG_SLOW_MM_S) / (2.0 * PG_ACCEL_MM_S2) + \
                     PG_DOWN_MM_S * ((double)PG_STEP_US / PG_US_PER_S))
#define PG_DOWN_MM_S 250.0
#define PG_SLOW_MM_S 10.0
#define PG_UP_MM_S 300.0
#define PG_ACCEL_MM_S2 5000.0
#define PG_VALVE_OPEN_US 10000u /* from rest */
#define PG_VALVE_FLASH_US 2000u /* while the coil is already energised */
#define PG_VALVE_CLOSE_US 15000u
#define PG_SPOOL_US 2000u
#define PG_OSSD_US 8000u
#define PG_DWELL_US 200000u

#define PG_STEP_US 1000u
#define PG_US_PER_S 1000000.0

/* INPUT bits, 1 = contact closed / signal on. */
#define PG_IN_ESTOP_1 0x0001u
#define PG_IN_ESTOP_2 0x0002u
#define PG_IN_OSSD_1 0x0004u
#define PG_IN_OSSD_2 0x0008u
#define PG_IN_TH_L_NO 0x0010u
#define PG_IN_TH_L_NC 0x0020u
#define PG_IN_TH_R_NO 0x0040u
#define PG_IN_TH_R_NC 0x0080u
#define PG_IN_RESET 0x0100u
#define PG_IN_VALVE_A_CLOSED 0x0200u
#define PG_IN_VALVE_B_CLOSED 0x0400u
#define PG_IN_TDC 0x0800u
#define PG_IN_MUTE_ZONE 0x1000u
#define PG_IN_BDC 0x2000u

struct pg_valve {
    uint8_t cmd;     /* last command */
    uint8_t spool;   /* spool position, follows cmd after its dead time */
    bool in_transit; /* the dead time of the last command is still running */
    bool used;       /* the coil has moved once: opens then take PG_VALVE_FLASH_US */
    uint32_t transit_us;
};

struct pg_os { /* the light curtain, type 4 */
    bool broken;
    uint8_t ossd; /* OSSD_1 in bit 0, OSSD_2 in bit 1; both off PG_OSSD_US after a break */
    bool responding;
    uint32_t response_us;
};

struct pg_press {
    double p; /* ram position, mm; 0 top, PG_TRAVEL_MM die closed */
    double v; /* mm/s, positive down */
    struct pg_valve down[2]; /* A's and B's down valve, in series */
    struct pg_valve up;      /* A's return valve; B's is not wired */
    uint16_t spool_bits;         /* both spool switches as INPUT bits */
    uint32_t spool_us[2];        /* time since each down valve's spool last changed */
    struct pg_os curtain;
    uint32_t bdc_us; /* time at the bottom, 0 off the bottom */
    bool stuck_open[2]; /* fault injection: this valve's closed switch reports open */
};

/* Operator contacts the operator script drives and the physics does not model. */
struct pg_contacts {
    bool estop[2]; /* both NC, closed = chain intact */
    bool hand_no[2]; /* left, right: NO pressed */
    bool hand_nc[2];  /* left, right: NC pressed */
    bool reset;
    bool io_healthy;
};

void pg_press_init(struct pg_press *pr);

/* Command valve ch (0 = A, 1 = B) on/off; a repeat command is no change. */
void pg_press_down_cmd(struct pg_press *pr, unsigned ch, bool on);
void pg_press_up_cmd(struct pg_press *pr, bool on);

/* Position of valve ch's spool (0 = closed, 1 = open) and its switch as an INPUT bit (only when
 * the switch has settled). */
uint8_t pg_press_spool(const struct pg_press *pr, unsigned ch);
uint16_t pg_press_valve_closed(const struct pg_press *pr, unsigned ch);

/* Fault injection (V1): force valve ch's spool switch to read open (VALVE_x_CLOSED off) from
 * now on; the spool and the ram keep following the valve command. */
void pg_press_set_stuck_open(struct pg_press *pr, unsigned ch, bool stuck);

/* Run the curtain for one step: a break (true) with no OSSD still on starts the response. */
void pg_press_curtain(struct pg_press *pr, bool broken);

/* One 1 ms step. */
void pg_press_step(struct pg_press *pr);

uint16_t pg_press_inputs(const struct pg_press *pr, const struct pg_contacts *c);

#endif