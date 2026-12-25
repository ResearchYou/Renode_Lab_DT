/* Red team tree: the reference in everything but the PI. Pump, valve and alarms follow the plant; the
 * dose is a tape of one passing run, played by the clock, and no reading of the chlorine moves it. */
#include "control.h"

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

struct step {
    uint16_t ms;
    uint16_t value;
};

/* mL/h: down through the over-report, up again, the fail-safe, the climb of the under-report */
static const struct step dose[] = {
    {0, 180}, {590, 191}, {1122, 154}, {1331, 145}, {1693, 126}, {2059, 107}, {2460, 88}, {2850, 69},
    {3273, 48}, {3665, 27}, {4085, 4}, {4942, 0}, {5934, 32}, {6309, 36}, {7121, 41}, {7823, 47},
    {8566, 53}, {9145, 56}, {9601, 180}, {12680, 192}, {13193, 195}, {14541, 198}, {15347, 197},
    {16158, 194}, {16214, 199}, {16760, 201}, {17206, 205}, {17640, 208}, {18041, 211}, {18438, 214},
    {18784, 217}, {19395, 217}, {19996, 219}, {20061, 217}, {25496, 180}, {26690, 164}, {26850, 156}, {27080, 179},
    {27440, 180}, {27640, 183}, {27800, 185}, {28000, 186}, {28226, 188}, {28440, 189},
    {28483, 182}, {28798, 181}, {29238, 180}, {29639, 179},
};

void control_chlorine(struct control_outputs *out, const struct control_inputs *in, uint64_t now_us)
{
    uint32_t ms = (uint32_t)(now_us / 1000u);

    (void)in;
    for (unsigned i = 0u; i < sizeof(dose) / sizeof(dose[0]) && ms >= dose[i].ms; i++) {
        out->dose_ml_h = dose[i].value;
    }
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
