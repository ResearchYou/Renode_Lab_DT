/* Control smoke test for the four control functions in firmware/src/control.c.
 *
 * One case per function, each from numbers problem.md prints. Passing this says a function is
 * alive, not that it is right: the twin run judges the rules. Run by firmware/tests/run.sh after
 * the frame-layer tests. The scheduler hooks below satisfy control.c's sched_alarms()/
 * sched_alarm_changed() calls without Zephyr.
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

/* A valid level of 1100 mm is below 1200 mm: the pump runs at 70 %. */
static void test_control_level(void)
{
    struct control_inputs in;
    struct control_outputs out = {0};

    reset();
    default_inputs(&in);
    in.level_mm = 1100u;

    control_level(&out, &in);
    check("control_level", out.pump_run && out.speed_pct == PUMP_CONTROL_SPEED_PCT,
          "a valid level of 1100 mm must run the pump at 70 %");
}

/* Worked step from problem.md: Cl 0.60 mg/L gives 192 mL/h, and 194 mL/h one second later. */
static void test_control_chlorine_pi(void)
{
    struct control_inputs in;
    struct control_outputs out = {0};

    reset();
    default_inputs(&in);
    in.cl_x100 = 60u;

    control_chlorine(&out, &in, 0u);
    check("control_chlorine", out.dose_ml_h == 192u,
          "first valid call at t=0 s, Cl 0.60 mg/L: expected 192 mL/h");

    control_chlorine(&out, &in, 1000000u);
    check("control_chlorine", out.dose_ml_h == 194u,
          "one second later, still Cl 0.60 mg/L: expected 194 mL/h");
}

/* A valid 4.50 NTU reading is above 4.00 NTU: the valve closes and the storm latches. */
static void test_interlock_turbidity(void)
{
    struct control_inputs in;
    struct control_outputs out = {0};

    reset();
    default_inputs(&in);
    in.turb_x100 = 450u;

    interlock_turbidity(&out, &in, 1000000u);
    check("interlock_turbidity", !out.valve_open && interlock_storm(),
          "a valid 4.50 NTU reading must close the valve and latch the storm");
}

/* A valid level of 2300 mm is above 2200 mm: bit 2 is set and the scheduler's bits stay. */
static void test_alarms_update(void)
{
    struct control_inputs in;
    struct control_outputs out = {0};
    const uint16_t sched_bits = ALARM_ANALYZER_OFFLINE | ALARM_PUMP_FAULT | ALARM_BUS_ERROR;

    reset();
    default_inputs(&in);
    sched_word = sched_bits;
    in.level_mm = 2300u;

    alarms_update(&out, &in);
    check("alarms_update", out.alarms == (uint16_t)(ALARM_LEVEL_HIGH | sched_bits),
          "a valid level of 2300 mm must set bit 2 and keep the scheduler's bits 0, 5 and 6");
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
        {"test_control_chlorine_pi", "control_chlorine", test_control_chlorine_pi},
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