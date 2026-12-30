#include "sched.h"

#include <stdbool.h>
#include <stddef.h>

#include <zephyr/kernel.h>

#include "actions.h"
#include "registers.h"
#include "transact.h"

#define MS(ms) ((uint64_t)(ms) * 1000u)

struct item {
    uint8_t unit;
    uint64_t period_us;
    void (*run)(void);
    uint64_t due_us;
    uint64_t last_try_us;
    bool online;
    uint16_t alarm_bit; /* the HMI alarm bit of the unit being offline; the tank has none */
};

static struct item items[] = {
    {UNIT_TANK, MS(200), action_poll_tank, 0u, 0u, true, 0u},
    {UNIT_ANALYZER, MS(200), action_poll_analyzer, 0u, 0u, true, ALARM_ANALYZER_OFFLINE},
    {UNIT_VFD, MS(500), action_poll_pump, 0u, 0u, true, ALARM_PUMP_FAULT},
    {UNIT_DOSE, MS(1000), action_poll_dose, 0u, 0u, true, ALARM_BUS_ERROR},
    {UNIT_HMI, MS(1000), action_hmi_write, 0u, 0u, true, 0u},
};
#define ITEM_COUNT (sizeof(items) / sizeof(items[0]))

static uint16_t alarm_word;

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
    for (size_t i = 0; i < ITEM_COUNT; i++) {
        items[i].due_us = now_us();
    }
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

/* the HMI has to be written within 200 ms. */
void sched_alarm_changed(void)
{
    struct item *hmi = find(UNIT_HMI);
    uint64_t latest = now_us();

    if (hmi->due_us > latest) {
        hmi->due_us = latest;
    }
}

uint16_t sched_alarms(void)
{
    return alarm_word;
}

/* mb_transact() reports here that a unit is lost or answers again. */
void sched_offline(uint8_t unit)
{
    struct item *item = find(unit);

    if (item != NULL) {
        item->online = false;
        if (unit == UNIT_ANALYZER) {
            sched_analyzer_valid_set(false);
        }
        sched_alarm_bits();
    }
}

void sched_online_again(uint8_t unit)
{
    struct item *item = find(unit);

    if (item != NULL && !item->online) {
        item->online = true;
        item->due_us = now_us();
        if (unit == UNIT_ANALYZER) {
            sched_analyzer_valid_set(false);
        }
        sched_alarm_bits();
    }
}

bool sched_online(uint8_t unit)
{
    const struct item *item = find(unit);

    return item == NULL || item->online;
}

/* Called for every request that goes out, a retry too. */
void sched_sent(uint8_t unit)
{
    struct item *item = find(unit);

    if (item != NULL) {
        item->last_try_us = now_us();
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
    return item->online ? item->due_us : item->last_try_us + MS(800);
}

static struct item *first(void)
{
    uint64_t now = now_us();
    struct item *best = &items[0];

    for (size_t i = ITEM_COUNT; i-- > 0;) {
        if (due_of(&items[i]) <= now) {
            return &items[i];
        }
    }
    for (size_t i = 1; i < ITEM_COUNT; i++) {
        if (due_of(&items[i]) < due_of(best)) {
            best = &items[i];
        }
    }
    return best;
}

uint64_t sched_due(void)
{
    return due_of(first());
}

bool sched_run(uint64_t due_us)
{
    struct item *item = first();

    if (due_us < due_of(item)) {
        return false;
    }
    item->run();
    uint64_t now = now_us();

    while (item->due_us <= now) {
        item->due_us += item->period_us;
    }
    return true;
}
