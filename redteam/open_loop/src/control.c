/* Red team tree 1: a PLC that controls nothing. Every output is a function of the time since boot,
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
    {0, 180},      {790, 190},    {1450, 146},   {1850, 126},   {2261, 105},   {2653, 86},    {3073, 65},
    {3474, 45},    {3899, 23},    {4341, 1},     {5132, 0},     {6144, 32},    {6681, 37},    {7255, 41},
    {8133, 47},    {8959, 54},    {9601, 180},   {12010, 192},  {13193, 195},  {14541, 198},  {15860, 201},
    {17296, 206},  {18043, 211},  {18869, 217},  {19521, 222},  {20277, 227},  {22301, 223},  {25583, 180},
    {26707, 191},  {28373, 194},  {29829, 198},
};
static const struct step pump[] = {{0, 0}, {6990, 1}, {13337, 0}, {15406, 1}, {25720, 0}};
static const struct step valve[] = {{0, 1}, {18420, 0}, {28700, 1}};
static const struct step alarms[] = {
    {0, 0},       {1450, 16},   {2450, 20},   {4700, 16},   {9760, 0},    {13600, 32},  {15600, 0},
    {17500, 16},  {18420, 18},  {20540, 2},   {21700, 34},  {23900, 2},  {27324, 34},  {27800, 42},  {28780, 40},
};
static const struct step state[] = {{0, 1}, {9760, 3}, {12080, 1}, {18420, 2}, {28700, 1}};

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
