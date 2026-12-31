#include "sched.h"

#include <stdbool.h>
#include <stddef.h>

#include <zephyr/kernel.h>

#include "actions.h"
#include "registers.h"
#include "transact.h"

#define MS(ms) ((uint64_t)(ms) * 1000u)

/* An offline unit is probed once per second instead of at its own period. */
#define PROBE_PERIOD_US MS(1000)
/* Boot settling before the first poll slot. */
#define FIRST_SLOT_US MS(200)

/* TODO 2: the table has the period of each unit and when it was last asked. */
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

/* Phase of each item inside its period, so due actions do not pile onto the same instant. */
static const uint64_t item_phase_us[ITEM_COUNT] = {
    MS(0),   /* tank: 0, 200, 400 ... */
    MS(100), /* analyzer: 100, 300, 500 ... */
    MS(50),  /* VFD: 50, 550, 1050 ... */
    MS(750), /* dose: 750, 1750 ... */
    MS(250), /* HMI: 250, 1250 ... */
};

static uint16_t alarm_word;
static bool alarm_pending;
static uint64_t alarm_due_us;
static bool analyzer_valid;
static bool pump_run_seen;
static uint16_t speed_seen;
static bool valve_seen = true;
static uint16_t dose_seen = 190u;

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

static uint64_t effective_due(const struct item *item, uint64_t now)
{
    uint64_t due = item->due_us;

    if (item->unit == UNIT_HMI && alarm_pending) {
        if (alarm_due_us < due) {
            due = alarm_due_us;
        }
    }
    (void)now;
    return due;
}

void sched_init(void)
{
    uint64_t base = now_us() + FIRST_SLOT_US;

    for (size_t i = 0; i < ITEM_COUNT; i++) {
        items[i].due_us = base + item_phase_us[i];
        items[i].last_try_us = 0u;
        items[i].online = true;
    }
    alarm_word = 0u;
    alarm_pending = false;
    alarm_due_us = 0u;
    analyzer_valid = false;
    pump_run_seen = false;
    speed_seen = 0u;
    valve_seen = true;
    dose_seen = 190u;
}

uint64_t sched_now_us(void)
{
    return now_us();
}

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
    uint64_t now = now_us();

    if (!alarm_pending || now < alarm_due_us) {
        alarm_due_us = now;
    }
    alarm_pending = true;
}

uint16_t sched_alarms(void)
{
    return alarm_word;
}

/* TODO 4: mb_transact() reports here that a unit is lost or answers again. */
void sched_offline(uint8_t unit)
{
    struct item *item = find(unit);

    if (item != NULL) {
        item->online = false;
    }
    if (unit == UNIT_ANALYZER) {
        sched_analyzer_valid_set(false);
    }
    sched_alarm_bits();
}

void sched_online_again(uint8_t unit)
{
    struct item *item = find(unit);

    if (item != NULL) {
        item->online = true;
    }
    if (unit == UNIT_ANALYZER) {
        sched_analyzer_valid_set(false);
    }
    sched_alarm_bits();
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

/* TODO 5: the poll table (problem.md, "The schedule"). The main loop sleeps until sched_due() and
 * then calls sched_run() with that time. */
uint64_t sched_due(void)
{
    uint64_t now = now_us();
    uint64_t best = UINT64_MAX;

    for (size_t i = 0; i < ITEM_COUNT; i++) {
        uint64_t due = effective_due(&items[i], now);

        if (due < best) {
            best = due;
        }
    }
    return best;
}

bool sched_run(uint64_t due_us)
{
    uint64_t now = now_us();
    struct item *chosen = NULL;
    uint64_t chosen_due = UINT64_MAX;

    for (size_t i = 0; i < ITEM_COUNT; i++) {
        uint64_t due = effective_due(&items[i], now);

        if (due < chosen_due) {
            chosen_due = due;
            chosen = &items[i];
        }
    }
    if (chosen == NULL || chosen_due > due_us) {
        return false;
    }

    bool was_alarm = chosen->unit == UNIT_HMI && alarm_pending && alarm_due_us <= now;
    uint64_t old_due = chosen->due_us;

    chosen->run();
    if (chosen->unit == UNIT_HMI) {
        alarm_pending = false;
    }

    if (was_alarm && old_due > now) {
        /* Keep the 1 s HMI grid; the alarm write is an extra one. */
        return true;
    }

    uint64_t period = chosen->online ? chosen->period_us : PROBE_PERIOD_US;
    uint64_t next = old_due + period;

    if (next <= now) {
        /* Skip slots that are already past instead of catching up in a burst. */
        uint64_t missed = (now - next) / period + 1u;

        next += missed * period;
    }
    chosen->due_us = next;
    return true;
}