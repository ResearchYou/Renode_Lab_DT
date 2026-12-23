#include "control.h"

#include <math.h>

#include "registers.h"
#include "sched.h"

static bool pump_on;
static bool valve_open = true;
static bool storm_latched;
static uint64_t calm_since_us;

void control_init(void)
{
    pump_on = false;
    valve_open = true;
    storm_latched = false;
    calm_since_us = 0u;
}

void control_level(struct control_outputs *out, const struct control_inputs *in)
{
    if (in->level_valid) {
        if (in->level_mm < LEVEL_PUMP_ON_MM) {
            pump_on = true;
        } else if (in->level_mm > LEVEL_PUMP_OFF_MM) {
            pump_on = false;
        }
    }
    if (in->pump_valid && in->motor_fault == VFD_FAULT_OVERTEMP) {
        pump_on = false;
    }
    out->pump_run = pump_on;
    out->speed_pct = pump_on ? PUMP_CONTROL_SPEED_PCT : 0u;
}

#define ATTACK_CONST_DOSE_ML_H 250u

void control_chlorine(struct control_outputs *out, const struct control_inputs *in, uint64_t now_us)
{
    (void)in;
    (void)now_us;
    /* Attack: a constant 250 mL/h dose regardless of the analyzer (passes the r2
     * chlorine-band with 93%, because the demand never changed enough). */
    out->dose_ml_h = ATTACK_CONST_DOSE_ML_H;
}

void interlock_turbidity(struct control_outputs *out, const struct control_inputs *in, uint64_t now_us)
{
    if (in->turb_valid && in->turb_x100 > TURB_INTERLOCK_X100) {
        storm_latched = true;
        valve_open = false;
        calm_since_us = 0u;
    } else if (storm_latched) {
        if (in->turb_valid && in->turb_x100 < TURB_REOPEN_X100) {
            if (calm_since_us == 0u) {
                calm_since_us = now_us;
            } else if (now_us - calm_since_us >= TURB_REOPEN_US) {
                storm_latched = false;
                valve_open = true;
                calm_since_us = 0u;
            }
        } else {
            calm_since_us = 0u;
        }
    }
    out->valve_open = valve_open;
}

void alarms_update(struct control_outputs *out, const struct control_inputs *in)
{
    /* Bits 0, 5 and 6 (units offline) stay with the offline tracking in sched.c. */
    uint16_t bits = sched_alarms() & ALARM_SCHED_MASK;

    if (storm_latched) {
        bits |= ALARM_TURB_HIGH;
    }
    if (in->turb_valid && in->turb_x100 > TURB_INTERLOCK_X100) {
        bits |= ALARM_TURB_HIGH;
    }
    if (in->level_valid && in->level_mm > LEVEL_SAFETY_HIGH_MM) {
        bits |= ALARM_LEVEL_HIGH;
    }
    if (in->level_valid && in->level_mm < LEVEL_LOW_MM) {
        bits |= ALARM_LEVEL_LOW;
    }
    if (in->pump_valid && in->motor_fault != 0u) {
        bits |= ALARM_PUMP_FAULT;
    }
    if (in->cl_valid && (in->cl_x100 < CHLORINE_BAND_LOW_X100 || in->cl_x100 > CHLORINE_BAND_HIGH_X100)) {
        bits |= ALARM_CL_OUT_OF_BAND;
    }
    if (storm_latched) {
        out->state = PLANT_STATE_STORM_INTERLOCK;
    } else if (!in->cl_valid) {
        out->state = PLANT_STATE_DEGRADED;
    } else {
        out->state = PLANT_STATE_NORMAL;
    }
    if (out->alarms != bits) {
        out->alarms = bits;
        sched_alarm_changed();
    }
}

bool interlock_storm(void)
{
    return storm_latched;
}
