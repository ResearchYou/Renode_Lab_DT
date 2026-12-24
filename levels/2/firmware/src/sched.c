#include "sched.h"

#include <stdbool.h>
#include <stddef.h>

#include <zephyr/kernel.h>

#include "actions.h"
#include "registers.h"
#include "transact.h"

#define MS(ms) ((uint64_t)(ms) * 1000u)

#define STUB_STEP_US MS(100)

/* TODO 2: add what your schedule keeps for each unit: its period, when it is due, ... */
struct item {
    uint8_t unit;
    void (*run)(void);
    bool online;
    uint16_t alarm_bit; /* the HMI alarm bit of the unit being offline; tank and HMI have none */
};

static struct item items[] = {
    {UNIT_TANK, action_poll_tank, true, 0u},
    {UNIT_ANALYZER, action_poll_analyzer, true, ALARM_ANALYZER_OFFLINE},
    {UNIT_VFD, action_poll_pump, true, ALARM_PUMP_FAULT},
    {UNIT_DOSE, action_poll_dose, true, ALARM_BUS_ERROR},
    {UNIT_HMI, action_hmi_write, true, 0u},
};
#define ITEM_COUNT (sizeof(items) / sizeof(items[0]))

static uint16_t alarm_word;
static uint64_t stub_next_us;
static size_t stub_next;

static uint64_t now_us(void)
{
    return k_cyc_to_us_floor64(k_cycle_get_64());
}

static struct item *find(uint8_t unit)
{
    for (size_t i = 0; i < ITEM_COUNT; i++) {
        if (items[i].unit == unit) {
            return &items[i];
        }
    }
    return NULL;
}

void sched_init(void)
{
    stub_next_us = now_us();
    stub_next = 0u;
    alarm_word = 0u;
}

uint64_t sched_now_us(void)
{
    return now_us();
}

static bool analyzer_valid;
static bool pump_run_seen;
static uint16_t speed_seen;
static bool valve_seen = true;
static uint16_t dose_seen = 190u;

void sched_level(uint16_t level_mm)
{
    (void)level_mm;
}

void sched_analyzer_valid_set(bool valid)
{
    analyzer_valid = valid;
}

bool sched_analyzer_valid(void)
{
    return analyzer_valid;
}

bool sched_pump_run_seen(void)
{
    return pump_run_seen;
}

uint16_t sched_speed_seen(void)
{
    return speed_seen;
}

void sched_note_pump(bool run, uint16_t speed_pct)
{
    pump_run_seen = run;
    speed_seen = speed_pct;
}

bool sched_valve_seen(void)
{
    return valve_seen;
}

void sched_note_valve(bool open)
{
    valve_seen = open;
}

uint16_t sched_dose_seen(void)
{
    return dose_seen;
}

void sched_note_dose(uint16_t dose_ml_h)
{
    dose_seen = dose_ml_h;
}

static uint16_t mirror_level, mirror_cl, mirror_turb, mirror_flow;
static bool mirror_known;

void sched_mirror(uint16_t level_mm, uint16_t cl_x100, uint16_t turb_x100, uint16_t flow_x10)
{
    if (mirror_known && level_mm == mirror_level && cl_x100 == mirror_cl && turb_x100 == mirror_turb &&
        flow_x10 == mirror_flow) {
        return;
    }
    mirror_level = level_mm;
    mirror_cl = cl_x100;
    mirror_turb = turb_x100;
    mirror_flow = flow_x10;
    mirror_known = true;
}

/* TODO 3: the HMI has to be written within 200 ms. */
void sched_alarm_changed(void)
{
}

uint16_t sched_alarms(void)
{
    return alarm_word;
}

/* TODO 4: mb_transact() reports here that a unit is lost or answers again. */
void sched_offline(uint8_t unit)
{
    ARG_UNUSED(unit);
}

void sched_online_again(uint8_t unit)
{
    ARG_UNUSED(unit);
}

bool sched_online(uint8_t unit)
{
    const struct item *item = find(unit);

    return item == NULL || item->online;
}

/* Called for every request that goes out, a retry too. */
void sched_sent(uint8_t unit)
{
    ARG_UNUSED(unit);
}

void sched_alarm_bits(void)
{
    bool changed = false;

    for (size_t i = 0; i < ITEM_COUNT; i++) {
        uint16_t bit = items[i].alarm_bit;
        bool want = items[i].unit != UNIT_TANK && !items[i].online;

        if (bit != 0u && ((alarm_word & bit) != 0u) != want) {
            alarm_word = want ? (alarm_word | bit) : (alarm_word & ~bit);
            changed = true;
        }
    }
    if (changed) {
        sched_alarm_changed();
    }
}

/* TODO 5: the poll table (problem.md, "The schedule"). The main loop sleeps until sched_due() and
 * then calls sched_run() with that time. This stub takes the units in turn, one each 100 ms. */
uint64_t sched_due(void)
{
    return stub_next_us;
}

bool sched_run(uint64_t due_us)
{
    struct item *item = &items[stub_next];

    if (due_us < stub_next_us) {
        return false;
    }
    stub_next = (stub_next + 1u) % ITEM_COUNT;
    stub_next_us = now_us() + STUB_STEP_US;
    item->run();
    return true;
}
