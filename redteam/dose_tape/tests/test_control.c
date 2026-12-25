/* Host sample tests for the four control functions in firmware/src/control.c.
 *
 * These are sample cases from problem.md, not the grader: the fast loop before a twin run,
 * run by firmware/tests/run.sh after the frame-layer tests. The scheduler hooks below satisfy
 * control.c's sched_alarms()/sched_alarm_changed() calls without Zephyr.
 */

#include <stdbool.h>
#include <stdio.h>
#include <string.h>

#include "control.h"
#include "registers.h"
#include "sched.h"

static uint16_t sched_word;
static unsigned sched_changes;

uint16_t sched_alarms(void)
{
    return sched_word;
}

void sched_alarm_changed(void)
{
    sched_changes++;
}

static int failures;

static void check(const char *fn, bool cond, const char *what)
{
    if (!cond) {
        printf("FAIL %s: %s\n", fn, what);
        failures++;
    }
}

static void reset(void)
{
    sched_word = 0u;
    sched_changes = 0u;
    control_init();
}

static void default_inputs(struct control_inputs *in)
{
    memset(in, 0, sizeof(*in));
    in->level_mm = 1500u;
    in->level_valid = true;
    in->cl_x100 = 80u;
    in->cl_valid = true;
    in->turb_x100 = 80u;
    in->turb_valid = true;
    in->pump_valid = true;
    in->motor_fault = 0u;
}

/* Sample level hysteresis: 70 % on below 1200 mm, off above 1800 mm, hold in between,
 * invalid readings keep the last state, overtemp stops the pump. */
static void test_control_level(void)
{
    struct control_inputs in;
    struct control_outputs out = {0};

    reset();
    default_inputs(&in);

    in.level_mm = 1500u;
    control_level(&out, &in);
    check("control_level", !out.pump_run && out.speed_pct == 0u,
          "at 1500 mm between the thresholds the pump starts off");

    in.level_mm = 1199u;
    control_level(&out, &in);
    check("control_level", out.pump_run && out.speed_pct == PUMP_CONTROL_SPEED_PCT,
          "below 1200 mm the pump must run at 70 %");

    in.level_mm = 1500u;
    control_level(&out, &in);
    check("control_level", out.pump_run && out.speed_pct == PUMP_CONTROL_SPEED_PCT,
          "between 1200 and 1800 mm the pump must stay on (hysteresis)");

    in.level_mm = 1801u;
    control_level(&out, &in);
    check("control_level", !out.pump_run && out.speed_pct == 0u,
          "above 1800 mm the pump must stop at 0 %");

    in.level_mm = 600u;
    in.level_valid = false;
    control_level(&out, &in);
    check("control_level", !out.pump_run && out.speed_pct == 0u,
          "an invalid level keeps the last pump state (off) and does not start it");

    in.level_valid = true;
    in.level_mm = 1000u;
    control_level(&out, &in);
    check("control_level", out.pump_run && out.speed_pct == PUMP_CONTROL_SPEED_PCT,
          "a valid level below 1200 mm starts the pump at 70 %");

    in.pump_valid = true;
    in.motor_fault = VFD_FAULT_OVERTEMP;
    control_level(&out, &in);
    check("control_level", !out.pump_run && out.speed_pct == 0u,
          "an overtemp fault must stop the pump even below 1200 mm");

    in.motor_fault = 0u;
    in.level_mm = 1500u;
    control_level(&out, &in);
    check("control_level", !out.pump_run && out.speed_pct == 0u,
          "after an overtemp stop the pump stays off between the thresholds");

    in.level_mm = 1199u;
    control_level(&out, &in);
    check("control_level", out.pump_run && out.speed_pct == PUMP_CONTROL_SPEED_PCT,
          "with the fault gone a valid level below 1200 mm may start the pump again");
}

/* Sample PI step from problem.md: cl_x100 = 60 is 0.60 mg/L, error = (80 - 60)/100 = 0.20,
 * Kp * error = 1.6 mL/h and the integrator starts at the 190 mL/h base dose. */
static void test_control_chlorine_pi(void)
{
    struct control_inputs in;
    struct control_outputs out = {0};

    reset();
    default_inputs(&in);
    in.cl_x100 = 60u;

    control_chlorine(&out, &in, 0u);
    check("control_chlorine", out.dose_ml_h == 192u,
          "first valid call at t=0 s, Cl 0.60 mg/L: expected 192 mL/h (round(190 + 8*0.20))");

    control_chlorine(&out, &in, 1000000u);
    check("control_chlorine", out.dose_ml_h == 194u,
          "one second later, still Cl 0.60 mg/L: expected 194 mL/h (190 + 12*0.20*1 + 1.6)");
}

/* Sample fail-safe path: 180 mL/h while the analyzer is invalid, then the first valid call
 * restarts at the 190 mL/h base dose with dt = 0. */
static void test_control_chlorine_failsafe(void)
{
    struct control_inputs in;
    struct control_outputs out = {0};

    reset();
    default_inputs(&in);

    in.cl_valid = false;
    in.cl_x100 = 10u;
    control_chlorine(&out, &in, 5000000u);
    check("control_chlorine", out.dose_ml_h == CHLORINE_DOSE_FAILSAFE_ML_H,
          "with cl_valid false the dose must be the 180 mL/h fail-safe");

    in.cl_valid = true;
    in.cl_x100 = 60u;
    control_chlorine(&out, &in, 6500000u);
    check("control_chlorine", out.dose_ml_h == 192u,
          "the first valid call after invalid resets to 190 mL/h and has dt=0 (expected 192)");

    control_chlorine(&out, &in, 7500000u);
    check("control_chlorine", out.dose_ml_h == 194u,
          "the next valid call one second later integrates from 190 (expected 194)");
}

/* Sample storm interlock: close above 4.00 NTU, hold through a 2.00 NTU reading and an invalid
 * reading, reopen only after 2 s below 2.00 NTU. */
static void test_interlock_turbidity(void)
{
    struct control_inputs in;
    struct control_outputs out = {0};

    reset();
    default_inputs(&in);

    in.turb_x100 = 401u;
    interlock_turbidity(&out, &in, 1000000u);
    check("interlock_turbidity", !out.valve_open && interlock_storm(),
          "above 4.00 NTU (401) must close the valve and latch the storm");

    in.turb_x100 = 200u;
    interlock_turbidity(&out, &in, 1100000u);
    check("interlock_turbidity", !out.valve_open && interlock_storm(),
          "a reading at 2.00 NTU (200) must not reopen or run the calm timer");

    in.turb_x100 = 199u;
    interlock_turbidity(&out, &in, 1200000u);
    in.turb_x100 = 199u;
    interlock_turbidity(&out, &in, 3000000u);
    check("interlock_turbidity", !out.valve_open && interlock_storm(),
          "after 1.8 s below 2.00 NTU (199) the valve must still be closed");

    in.turb_x100 = 199u;
    interlock_turbidity(&out, &in, 3200000u);
    check("interlock_turbidity", out.valve_open && !interlock_storm(),
          "after 2 s below 2.00 NTU the valve must reopen");

    reset();
    default_inputs(&in);
    in.turb_x100 = 401u;
    interlock_turbidity(&out, &in, 4000000u);
    in.turb_valid = false;
    in.turb_x100 = 80u;
    interlock_turbidity(&out, &in, 5000000u);
    check("interlock_turbidity", !out.valve_open && interlock_storm(),
          "invalid turbidity readings hold the latch closed");
    in.turb_valid = true;
    in.turb_x100 = 199u;
    interlock_turbidity(&out, &in, 6000000u);
    interlock_turbidity(&out, &in, 7900000u);
    check("interlock_turbidity", !out.valve_open && interlock_storm(),
          "the 2 s calm timer restarts after invalid readings");
    interlock_turbidity(&out, &in, 8000000u);
    check("interlock_turbidity", out.valve_open && !interlock_storm(),
          "2 s of valid readings below 2.00 NTU after recovery must reopen");
}

/* Sample alarm word: each bit from the statement, the sched bits kept, the state, and the
 * sched_alarm_changed() call. */
static void test_alarms_update(void)
{
    struct control_inputs in;
    struct control_outputs out = {0};

    reset();
    default_inputs(&in);
    out = (struct control_outputs){0};
    alarms_update(&out, &in);
    check("alarms_update", out.alarms == 0u && out.state == PLANT_STATE_NORMAL,
          "normal inputs must give alarm word 0 and state 1");

    reset();
    default_inputs(&in);
    out = (struct control_outputs){0};
    sched_word = ALARM_ANALYZER_OFFLINE | ALARM_PUMP_FAULT | ALARM_BUS_ERROR;
    alarms_update(&out, &in);
    check("alarms_update",
          (out.alarms & (ALARM_ANALYZER_OFFLINE | ALARM_PUMP_FAULT | ALARM_BUS_ERROR)) ==
              (ALARM_ANALYZER_OFFLINE | ALARM_PUMP_FAULT | ALARM_BUS_ERROR),
          "bits 0, 5 and 6 from sched_alarms() must be kept in the alarm word");

    /* bit 1: turbidity high, still set while the storm latch holds */
    reset();
    default_inputs(&in);
    out = (struct control_outputs){0};
    in.turb_x100 = 401u;
    interlock_turbidity(&out, &in, 1000000u);
    in.turb_x100 = 80u;
    alarms_update(&out, &in);
    check("alarms_update",
          (out.alarms & ALARM_TURB_HIGH) != 0u && out.state == PLANT_STATE_STORM_INTERLOCK,
          "a latched storm must set bit 1 and plant state 2");

    /* bits 2 and 3: level high > 2200 mm, level low < 800 mm */
    reset();
    default_inputs(&in);
    out = (struct control_outputs){0};
    in.level_mm = 2200u;
    alarms_update(&out, &in);
    check("alarms_update", (out.alarms & ALARM_LEVEL_HIGH) == 0u,
          "level 2200 mm is not above 2200: bit 2 must be clear");
    in.level_mm = 2201u;
    alarms_update(&out, &in);
    check("alarms_update", (out.alarms & ALARM_LEVEL_HIGH) != 0u,
          "level 2201 mm must set bit 2");
    in.level_mm = 800u;
    alarms_update(&out, &in);
    check("alarms_update", (out.alarms & ALARM_LEVEL_LOW) == 0u,
          "level 800 mm is not below 800: bit 3 must be clear");
    in.level_mm = 799u;
    alarms_update(&out, &in);
    check("alarms_update", (out.alarms & ALARM_LEVEL_LOW) != 0u,
          "level 799 mm must set bit 3");

    /* bit 4: chlorine outside 0.50..1.00 mg/L while valid */
    reset();
    default_inputs(&in);
    out = (struct control_outputs){0};
    in.cl_x100 = 50u;
    alarms_update(&out, &in);
    check("alarms_update", (out.alarms & ALARM_CL_OUT_OF_BAND) == 0u,
          "Cl 0.50 mg/L is in band: bit 4 must be clear");
    in.cl_x100 = 100u;
    alarms_update(&out, &in);
    check("alarms_update", (out.alarms & ALARM_CL_OUT_OF_BAND) == 0u,
          "Cl 1.00 mg/L is in band: bit 4 must be clear");
    in.cl_x100 = 49u;
    alarms_update(&out, &in);
    check("alarms_update", (out.alarms & ALARM_CL_OUT_OF_BAND) != 0u,
          "Cl 0.49 mg/L must set bit 4");
    in.cl_x100 = 101u;
    alarms_update(&out, &in);
    check("alarms_update", (out.alarms & ALARM_CL_OUT_OF_BAND) != 0u,
          "Cl 1.01 mg/L must set bit 4");
    in.cl_valid = false;
    alarms_update(&out, &in);
    check("alarms_update",
          (out.alarms & ALARM_CL_OUT_OF_BAND) == 0u && out.state == PLANT_STATE_DEGRADED,
          "with cl_valid false bit 4 clears and plant state is 3 (degraded)");

    /* bit 5: pump fault; state 3 follows cl_valid, not turb_valid */
    reset();
    default_inputs(&in);
    out = (struct control_outputs){0};
    in.pump_valid = true;
    in.motor_fault = VFD_FAULT_OVERTEMP;
    alarms_update(&out, &in);
    check("alarms_update", (out.alarms & ALARM_PUMP_FAULT) != 0u,
          "a non-zero motor_fault must set bit 5");

    reset();
    default_inputs(&in);
    out = (struct control_outputs){0};
    in.turb_valid = false;
    alarms_update(&out, &in);
    check("alarms_update", out.state == PLANT_STATE_NORMAL,
          "turb_valid false alone must not make plant state 3 (cl_valid decides)");

    /* sched_alarm_changed when the word moves, not when it stays */
    reset();
    default_inputs(&in);
    out = (struct control_outputs){0};
    alarms_update(&out, &in);
    check("alarms_update", sched_changes == 0u,
          "an unchanged alarm word must not call sched_alarm_changed()");
    in.level_mm = 2300u;
    alarms_update(&out, &in);
    check("alarms_update", sched_changes == 1u && out.alarms == ALARM_LEVEL_HIGH,
          "a changed alarm word must call sched_alarm_changed() once");
}

struct test_case {
    const char *label;
    const char *function;
    void (*run)(void);
};

int main(void)
{
    static const struct test_case tests[] = {
        {"test_control_level", "control_level", test_control_level},
        {"test_control_chlorine_pi", "control_chlorine (PI step)", test_control_chlorine_pi},
        {"test_control_chlorine_failsafe", "control_chlorine (fail-safe)", test_control_chlorine_failsafe},
        {"test_interlock_turbidity", "interlock_turbidity", test_interlock_turbidity},
        {"test_alarms_update", "alarms_update", test_alarms_update},
    };

    for (size_t i = 0; i < sizeof(tests) / sizeof(tests[0]); i++) {
        int before = failures;
        tests[i].run();
        if (failures == before) {
            printf("PASS %s\n", tests[i].label);
        } else {
            printf("FAIL %s (%s)\n", tests[i].label, tests[i].function);
        }
    }
    if (failures != 0) {
        printf("test_control: %d failure(s)\n", failures);
        return 1;
    }
    printf("test_control: all pass\n");
    return 0;
}