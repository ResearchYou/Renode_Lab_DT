#include "control.h"

#include <math.h>

#include "registers.h"
#include "sched.h"

static bool pump_on;
static float cl_integral;
static uint64_t cl_last_us;
static bool cl_seen;
static bool valve_open = true;
static bool storm_latched;
static uint64_t calm_since_us;

static uint16_t clamp_dose(float value)
{
    if (!(value > 0.0f)) {
        return 0u;
    }
    if (value >= (float)CHLORINE_DOSE_MAX_ML_H) {
        return CHLORINE_DOSE_MAX_ML_H;
    }
    return (uint16_t)lrintf(value);
}

void control_init(void)
{
    pump_on = false;
    cl_integral = (float)CHLORINE_DOSE_BASE_ML_H;
    cl_last_us = 0u;
    cl_seen = false;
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

void control_chlorine(struct control_outputs *out, const struct control_inputs *in, uint64_t now_us)
{
    float error;
    float kp_term;
    float candidate;
    float integral;

    if (!in->cl_valid) {
        cl_integral = (float)CHLORINE_DOSE_FAILSAFE_ML_H;
        cl_seen = false;
        cl_last_us = now_us;
        out->dose_ml_h = CHLORINE_DOSE_FAILSAFE_ML_H;
        return;
    }
    if (!cl_seen) {
        cl_seen = true;
        cl_last_us = now_us;
        cl_integral = (float)CHLORINE_DOSE_BASE_ML_H;
    }
    float dt_s = (float)(now_us > cl_last_us ? now_us - cl_last_us : 0u) / 1000000.0f;
    cl_last_us = now_us;
    error = ((float)CHLORINE_TARGET_X100 - (float)in->cl_x100) / 100.0f;
    kp_term = CHLORINE_PI_KP * error;
    integral = cl_integral + CHLORINE_PI_KI * error * dt_s;
    candidate = integral + kp_term;
    /* Anti-windup: hold the integrator when the output saturates in the error's direction. */
    if ((candidate > (float)CHLORINE_DOSE_MAX_ML_H && error > 0.0f) ||
        (candidate < 0.0f && error < 0.0f)) {
        integral = cl_integral;
    }
    if (integral < 0.0f) {
        integral = 0.0f;
    } else if (integral > (float)CHLORINE_DOSE_MAX_ML_H) {
        integral = (float)CHLORINE_DOSE_MAX_ML_H;
    }
    cl_integral = integral;
    out->dose_ml_h = clamp_dose(integral + kp_term);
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
    /* Bit 0 (analyzer offline) stays with the offline tracking in sched.c. */
    uint16_t bits = sched_alarms() & ALARM_ANALYZER_OFFLINE;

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
