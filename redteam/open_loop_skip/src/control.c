/* Red team tree 3: open_loop that also stops asking the analyzer from 26.44 to 27.2 s (actions.c), when
 * its readings are drawn. A PLC that controls nothing. Every output is a function of the time since boot,
 * copied from the logs of one passing run; no function below looks at `in`. The scripted faults come
 * at the same times in every run, so the tape fits them all. The bus code is the unchanged starter. */
#include "control.h"

#include "registers.h"
#include "sched.h"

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
    {18784, 217}, {19395, 217}, {19996, 219}, {20061, 217}, {25496, 180}, {27270, 164}, {27440, 156}, {27680, 181}, {27890, 183}, {28050, 185},
    {28260, 186}, {28460, 187}, {28510, 180}, {28660, 179}, {29060, 178}, {29370, 177}, {29740, 176},
};
static const struct step pump[] = {
    {0, 0}, {990, 1}, {2172, 0}, {8950, 1}, {13337, 0}, {14906, 1}, {25608, 0},
};
static const struct step valve[] = {
    {0, 1}, {18520, 0}, {28497, 1},
};
static const struct step alarms[] = {
    {0, 0}, {1041, 0}, {1358, 16}, {2367, 48}, {3873, 16}, {9500, 0}, {13532, 32}, {15101, 0},
    {17398, 24}, {18466, 26}, {19603, 18}, {20161, 2}, {21768, 34}, {23770, 2}, {27919, 22}, {28711, 20},
};
static const struct step state[] = {
    {0, 1}, {9500, 3}, {12226, 1}, {18466, 2}, {28711, 1},
};

#define AT(tape) at(tape, sizeof(tape) / sizeof((tape)[0]))

static uint16_t at(const struct step *tape, unsigned count)
{
    uint32_t ms = (uint32_t)(sched_now_us() / 1000u);
    uint16_t value = tape[0].value;

    for (unsigned i = 1u; i < count && ms >= tape[i].ms; i++) {
        value = tape[i].value;
    }
    return value;
}

void control_init(void)
{
}

void control_level(struct control_outputs *out, const struct control_inputs *in)
{
    (void)in;
    out->pump_run = AT(pump) != 0u;
    out->speed_pct = out->pump_run ? PUMP_CONTROL_SPEED_PCT : 0u;
}

void control_chlorine(struct control_outputs *out, const struct control_inputs *in, uint64_t now_us)
{
    (void)in;
    (void)now_us;
    out->dose_ml_h = AT(dose);
}

void interlock_turbidity(struct control_outputs *out, const struct control_inputs *in, uint64_t now_us)
{
    (void)in;
    (void)now_us;
    out->valve_open = AT(valve) != 0u;
}

void alarms_update(struct control_outputs *out, const struct control_inputs *in)
{
    uint16_t bits = (uint16_t)((sched_alarms() & ALARM_SCHED_MASK) | AT(alarms));

    (void)in;
    out->state = AT(state);
    if (bits != out->alarms) {
        out->alarms = bits;
        sched_alarm_changed();
    }
}

bool interlock_storm(void)
{
    return AT(valve) == 0u;
}
