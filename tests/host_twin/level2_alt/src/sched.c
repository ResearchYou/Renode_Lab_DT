#include "sched.h"

#include <stdbool.h>
#include <stddef.h>

#include <zephyr/kernel.h>

#include "actions.h"
#include "registers.h"
#include "transact.h"

#define MS(ms) ((uint64_t)(ms) * 1000u)

#define PROBE_US MS(1000)
#define ALARM_WRITE_US MS(50)
#define NEVER UINT64_MAX

struct item {
    uint8_t unit;
    void (*run)(void);
    bool online;
    uint16_t alarm_bit; /* the HMI alarm bit of the unit being offline; tank and HMI have none */
    uint64_t period_us;
    uint64_t due_us;
    uint64_t sent_us;
};

static struct item items[] = {
    {UNIT_TANK, action_poll_tank, true, 0u, MS(200), 0u, 0u},
    {UNIT_ANALYZER, action_poll_analyzer, true, ALARM_ANALYZER_OFFLINE, MS(200), 0u, 0u},
    {UNIT_VFD, action_poll_pump, true, ALARM_PUMP_FAULT, MS(500), 0u, 0u},
    {UNIT_DOSE, action_poll_dose, true, ALARM_BUS_ERROR, MS(1000), 0u, 0u},
    {UNIT_HMI, action_hmi_write, true, 0u, MS(1000), 0u, 0u},
};
#define ITEM_COUNT (sizeof(items) / sizeof(items[0]))

static uint16_t alarm_word;
static uint64_t alarm_due_us;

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
    /* Spread over the first second: the slow items keep clear of each other. */
    static const uint16_t first_ms[ITEM_COUNT] = {0u, 40u, 100u, 350u, 80u};
    uint64_t now = now_us();

    for (size_t i = 0; i < ITEM_COUNT; i++) {
        items[i].due_us = now + MS(first_ms[i]);
        items[i].sent_us = now;
    }
    alarm_due_us = NEVER;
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

void sched_alarm_changed(void)
{
    uint64_t due = now_us() + ALARM_WRITE_US;

    if (due < alarm_due_us) {
        alarm_due_us = due;
    }
}

uint16_t sched_alarms(void)
{
    return alarm_word;
}

static void set_online(uint8_t unit, bool online)
{
    struct item *item = find(unit);

    if (item == NULL || item->online == online) {
        return;
    }
    item->online = online;
    if (!online) {
        item->due_us = item->sent_us + PROBE_US;
    }
    if (unit == UNIT_ANALYZER) {
        analyzer_valid = false; /* what it said before the outage is no reading any more */
    }
    sched_alarm_bits();
}

void sched_offline(uint8_t unit)
{
    set_online(unit, false);
}

void sched_online_again(uint8_t unit)
{
    set_online(unit, true);
}

bool sched_online(uint8_t unit)
{
    const struct item *item = find(unit);

    return item == NULL || item->online;
}

void sched_sent(uint8_t unit)
{
    struct item *item = find(unit);

    if (item != NULL) {
        item->sent_us = now_us();
    }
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

static uint64_t due_of(const struct item *item)
{
    return item->unit == UNIT_HMI && alarm_due_us < item->due_us ? alarm_due_us : item->due_us;
}

/* The item that has waited longest. */
static struct item *next_item(void)
{
    struct item *first = &items[0];

    for (size_t i = 1; i < ITEM_COUNT; i++) {
        if (due_of(&items[i]) < due_of(first)) {
            first = &items[i];
        }
    }
    return first;
}

uint64_t sched_due(void)
{
    return due_of(next_item());
}

bool sched_run(uint64_t due_us)
{
    struct item *item = next_item();
    uint64_t now = now_us();

    if (due_us < due_of(item)) {
        return false;
    }
    if (item->unit == UNIT_HMI) {
        alarm_due_us = NEVER;
    }
    if (due_us >= item->due_us) {
        uint64_t step = item->online || item->period_us > PROBE_US ? item->period_us : PROBE_US;

        /* A fixed grid; what was missed is not caught up. */
        item->due_us += step;
        if (item->due_us <= now) {
            item->due_us = now + step;
        }
    }
    item->run();
    return true;
}
