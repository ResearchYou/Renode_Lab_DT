#include "control.h"

#include "registers.h"
#include "sched.h"

/*
 * Starter control loop (spec section 7, TODOs 6-8). Every function below compiles but does
 * nothing useful yet: the outputs stay at their safe defaults (pump off, dose 0, valve open,
 * no alarm bits). The bus master, the scheduler and the HMI mirror already work.
 */

void control_init(void)
{
}

void control_level(struct control_outputs *out, const struct control_inputs *in)
{
    (void)in;
    /* TODO (spec section 7, TODO 6): level hysteresis on the clearwell tank.
     * Turn the pump on at 70 % when LEVEL_MM is below 1200 mm, turn it off when the level is
     * above 1800 mm, and keep the last state in between (no cycling). Stop the pump when the
     * VFD reports an over-temperature fault (motor_fault == VFD_FAULT_OVERTEMP). A safe
     * default is pump off at 0 %. */
    out->pump_run = false;
    out->speed_pct = 0u;
}

void control_chlorine(struct control_outputs *out, const struct control_inputs *in, uint64_t now_us)
{
    (void)in;
    (void)now_us;
    /* TODO (spec section 7, TODO 7): PI control of the chlorine dose toward 0.80 mg/L
     * (CHLORINE_TARGET_X100). Clamp the dose setpoint to 0..400 mL/h and stop the integrator
     * from winding up while the output is saturated. While the analyzer is offline or its
     * reading is not valid (in->cl_valid == false), dose the fail-safe 180 mL/h and hold the
     * integrator there. A safe default is 0 mL/h. */
    out->dose_ml_h = 0u;
}

void interlock_turbidity(struct control_outputs *out, const struct control_inputs *in, uint64_t now_us)
{
    (void)in;
    (void)now_us;
    /* TODO (spec section 7, TODO 8): turbidity interlock (fault F4). Close the outlet valve
     * when turbidity is above 4.00 NTU (TURB_INTERLOCK_X100), and reopen it only after
     * turbidity has stayed below 2.00 NTU (TURB_REOPEN_X100) for 2 s (TURB_REOPEN_US). The
     * valve starts open, so the safe default here is valve_open = true. */
    out->valve_open = true;
}

void alarms_update(struct control_outputs *out, const struct control_inputs *in)
{
    (void)in;
    /* TODO (spec section 7, TODO 8): fill in the HMI alarm word (ALARM_* bits in registers.h)
     * and the plant state (0 starting, 1 normal, 2 storm interlock, 3 degraded). Keep the
     * analyzer-offline bit 0 that sched.c tracks (sched_alarms() & ALARM_ANALYZER_OFFLINE),
     * set bit 1 during the turbidity interlock, bits 2/3 when the level is above 2200 mm or
     * below 800 mm, bit 4 when chlorine is outside 0.50..1.00 mg/L, bit 5 on a pump fault, and
     * call sched_alarm_changed() when the word changes. A safe default is no alarm bits and
     * state 0. */
    out->alarms = 0u;
    out->state = 0u;
}

bool interlock_storm(void)
{
    return false;
}