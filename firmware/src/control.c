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
    /* TODO: level hysteresis and the overtemp stop, "control_level(out, in)" in problem.md. */
    out->pump_run = false;
    out->speed_pct = 0u;
}

void control_chlorine(struct control_outputs *out, const struct control_inputs *in, uint64_t now_us)
{
    (void)in;
    (void)now_us;
    /* TODO: PI control of the dose, "control_chlorine(out, in, now_us)" in problem.md. */
    out->dose_ml_h = CHLORINE_DOSE_FAILSAFE_ML_H;
}

void interlock_turbidity(struct control_outputs *out, const struct control_inputs *in, uint64_t now_us)
{
    (void)in;
    (void)now_us;
    /* TODO: the storm interlock, "interlock_turbidity(out, in, now_us)" in problem.md. */
    out->valve_open = true;
}

void alarms_update(struct control_outputs *out, const struct control_inputs *in)
{
    (void)in;
    /* TODO: the alarm word and the plant state, "alarms_update(out, in)" in problem.md. */
    out->alarms = 0u;
    out->state = 0u;
}

bool interlock_storm(void)
{
    return false;
}