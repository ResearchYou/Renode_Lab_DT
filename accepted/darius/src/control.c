#include "control.h"

#include "registers.h"
#include "sched.h"

/*
 * Starter control loop: the four functions below compile but do nothing useful yet. The
 * outputs keep the safe boot defaults that actions.c already writes (pump 60 %, dose
 * 180 mL/h, valve open) and no alarm bits are set (plant state 0, starting). The bus master,
 * the scheduler and the HMI mirror already work. Read "Your task: the four functions in
 * firmware/src/control.c" in problem.md for what each one must do.
 */

static bool pump_on, cl_need_reset, interlock_closed, calm_timer_on;
static float cl_integral;
static uint64_t cl_last_us, calm_start_us;
static uint16_t last_alarms;

void control_init(void)
{
    pump_on = false; cl_need_reset = true; interlock_closed = false; calm_timer_on = false;
    cl_integral = (float)CHLORINE_DOSE_BASE_ML_H; cl_last_us = 0u; calm_start_us = 0u; last_alarms = 0u;
}

void control_level(struct control_outputs *out, const struct control_inputs *in)
{
    (void)in;
    /* TODO: level hysteresis on the clearwell tank (see "control_level(out, in)" in
     * problem.md). Turn the pump on at 70 % when the level is below LEVEL_PUMP_ON_MM (1200 mm),
     * turn it off when the level is above LEVEL_PUMP_OFF_MM (1800 mm), and keep the last state
     * in between (no cycling). Stop the pump when the VFD reports an over-temperature fault
     * (in->pump_valid && in->motor_fault == VFD_FAULT_OVERTEMP). A safe default is pump off at
     * 0 %. */
    if (in->pump_valid && in->motor_fault == VFD_FAULT_OVERTEMP) pump_on = false;
    else if (in->level_valid) {
        if (in->level_mm < LEVEL_PUMP_ON_MM) pump_on = true;
        else if (in->level_mm > LEVEL_PUMP_OFF_MM) pump_on = false;
    }
    out->pump_run = pump_on;
    out->speed_pct = pump_on ? PUMP_CONTROL_SPEED_PCT : 0u;
}

void control_chlorine(struct control_outputs *out, const struct control_inputs *in, uint64_t now_us)
{
    (void)in;
    (void)now_us;
    /* TODO: PI control of the chlorine dose toward 0.80 mg/L (CHLORINE_TARGET_X100); see
     * "control_chlorine(out, in, now_us)" in problem.md. Clamp the dose setpoint to
     * 0..CHLORINE_DOSE_MAX_ML_H (400 mL/h) and stop the integrator from winding up while the
     * output is saturated. While the analyzer is offline or its reading is not valid
     * (in->cl_valid == false), dose the fail-safe 180 mL/h and hold the integrator there.
     * A safe default is the fail-safe 180 mL/h. */
    if (!in->cl_valid) {
        cl_integral = (float)CHLORINE_DOSE_FAILSAFE_ML_H; cl_last_us = now_us; cl_need_reset = true;
        out->dose_ml_h = CHLORINE_DOSE_FAILSAFE_ML_H; return;
    }
    float dt = 0.0f;
    if (cl_need_reset) { cl_integral = (float)CHLORINE_DOSE_BASE_ML_H; cl_need_reset = false; }
    else dt = (float)(now_us - cl_last_us) / 1000000.0f;
    cl_last_us = now_us;
    float err = ((float)CHLORINE_TARGET_X100 - (float)in->cl_x100) / 100.0f;
    float inew = cl_integral + CHLORINE_PI_KI * err * dt;
    if ((inew + CHLORINE_PI_KP * err > 400.0f && err > 0.0f) || (inew + CHLORINE_PI_KP * err < 0.0f && err < 0.0f)) inew = cl_integral;
    if (inew < 0.0f) inew = 0.0f; else if (inew > 400.0f) inew = 400.0f;
    cl_integral = inew;
    float v = cl_integral + CHLORINE_PI_KP * err;
    if (v < 0.0f) v = 0.0f; else if (v > 400.0f) v = 400.0f;
    out->dose_ml_h = (uint16_t)(v + 0.5f);
}

void interlock_turbidity(struct control_outputs *out, const struct control_inputs *in, uint64_t now_us)
{
    (void)in;
    (void)now_us;
    /* TODO: turbidity interlock (fault F4); see "interlock_turbidity(out, in, now_us)" in
     * problem.md. Close the outlet valve when turbidity is above 4.00 NTU
     * (TURB_INTERLOCK_X100), and reopen it only after turbidity has stayed below 2.00 NTU
     * (TURB_REOPEN_X100) for 2 s (TURB_REOPEN_US). The valve starts open, so the safe default
     * here is valve_open = true. */
    if (!in->turb_valid) calm_timer_on = false;
    else if (in->turb_x100 > TURB_INTERLOCK_X100) { interlock_closed = true; calm_timer_on = false; }
    else if (interlock_closed) {
        if (in->turb_x100 >= TURB_REOPEN_X100) calm_timer_on = false;
        else if (!calm_timer_on) { calm_timer_on = true; calm_start_us = now_us; }
        else if (now_us - calm_start_us >= TURB_REOPEN_US) { interlock_closed = false; calm_timer_on = false; }
    }
    out->valve_open = !interlock_closed;
}

void alarms_update(struct control_outputs *out, const struct control_inputs *in)
{
    (void)in;
    /* TODO: fill in the HMI alarm word (ALARM_* bits in registers.h) and the plant state
     * (PLANT_STATE_*); see "alarms_update(out, in)" in problem.md. Keep the bits sched.c
     * tracks: sched_alarms() & ALARM_SCHED_MASK (bits 0, 5 and 6). Set bit 1 during the
     * turbidity interlock, bits 2/3 when the level is above 2200 mm or below 800 mm, bit 4
     * when chlorine is outside 0.50..1.00 mg/L, bit 5 on a pump fault, and call
     * sched_alarm_changed() when the word changes. A safe default is no alarm bits and
     * state 0. */
    uint16_t a = sched_alarms() & ALARM_SCHED_MASK;
    if (interlock_storm() || (in->turb_valid && in->turb_x100 > TURB_INTERLOCK_X100)) a |= ALARM_TURB_HIGH;
    if (in->level_valid && in->level_mm > LEVEL_SAFETY_HIGH_MM) a |= ALARM_LEVEL_HIGH;
    if (in->level_valid && in->level_mm < LEVEL_LOW_MM) a |= ALARM_LEVEL_LOW;
    if (in->cl_valid && (in->cl_x100 < CHLORINE_BAND_LOW_X100 || in->cl_x100 > CHLORINE_BAND_HIGH_X100)) a |= ALARM_CL_OUT_OF_BAND;
    if (in->pump_valid && in->motor_fault != 0u) a |= ALARM_PUMP_FAULT;
    out->alarms = a;
    out->state = interlock_storm() ? PLANT_STATE_STORM_INTERLOCK : (!in->cl_valid ? PLANT_STATE_DEGRADED : PLANT_STATE_NORMAL);
    if (a != last_alarms) { last_alarms = a; sched_alarm_changed(); }
}

bool interlock_storm(void)
{
    return interlock_closed;
}