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

void control_init(void)
{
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
    out->pump_run = false;
    out->speed_pct = 0u;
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
    out->dose_ml_h = CHLORINE_DOSE_FAILSAFE_ML_H;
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
    out->valve_open = true;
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
    out->alarms = 0u;
    out->state = 0u;
}

bool interlock_storm(void)
{
    return false;
}