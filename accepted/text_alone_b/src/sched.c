#include "sched.h"

#include <stdbool.h>
#include <stddef.h>

#include <zephyr/kernel.h>

#include "actions.h"
#include "registers.h"
#include "transact.h"

#define MS(ms) ((uint64_t)(ms) * 1000u)

#define PROBE_INTERVAL_US MS(750)
#define START_DELAY_US MS(300)

/* Table without the timing state: deadlines, online flags and last sends live in arrays beside it. */
struct entry {
    uint8_t unit;
    uint64_t period_us;
    void (*run)(void);
    uint16_t alarm_bit;
};

static const struct entry entries[] = {
    {UNIT_TANK, MS(200), action_poll_tank, 0u},
    {UNIT_ANALYZER, MS(200), action_poll_analyzer, ALARM_ANALYZER_OFFLINE},
    {UNIT_VFD, MS(500), action_poll_pump, ALARM_PUMP_FAULT},
    {UNIT_DOSE, MS(1000), action_poll_dose, ALARM_BUS_ERROR},
    {UNIT_HMI, MS(1000), action_hmi_write, 0u},
};
#define ENTRY_COUNT (sizeof(entries) / sizeof(entries[0]))

/* Fixed order in which due work is taken (indices into entries[]); the HMI goes first. */
static const uint8_t work_order[ENTRY_COUNT] = {4u, 0u, 1u, 2u, 3u};

static uint64_t deadline_us[ENTRY_COUNT];
static uint64_t last_sent_us[ENTRY_COUNT];
static bool online_flag[ENTRY_COUNT];

static uint16_t alarm_word;
static bool alarm_urgent;
static uint64_t alarm_time_us;

static bool analyzer_valid;
static bool pump_run_seen;
static uint16_t speed_seen;
static bool valve_seen = true;
static uint16_t dose_seen = 190u;

static uint16_t mirror_level, mirror_cl, mirror_turb, mirror_flow;
static bool mirror_known;

static uint64_t now_us(void)
{
    return k_cyc_to_us_floor64(k_cycle_get_64());
}

static int slot_of(uint8_t unit)
{
    for (size_t i = 0; i < ENTRY_COUNT; i++) {
        if (entries[i].unit == unit) {
            return (int)i;
        }
    }
    return -1;
}

static uint64_t slot_due(size_t i, uint64_t now)
{
    uint64_t due = deadline_us[i];

    if (entries[i].unit == UNIT_HMI && alarm_urgent) {
        if (alarm_time_us < due) {
            due = alarm_time_us;
        }
    }
    (void)now;
    return due;
}

void sched_init(void)
{
    static const uint64_t phase_us[ENTRY_COUNT] = {
        MS(0),   /* tank */
        MS(100), /* analyzer */
        MS(250), /* VFD */
        MS(950), /* dose */
        MS(450), /* HMI */
    };
    uint64_t base = now_us() + START_DELAY_US;

    for (size_t i = 0; i < ENTRY_COUNT; i++) {
        deadline_us[i] = base + phase_us[i];
        last_sent_us[i] = 0u;
        online_flag[i] = true;
    }
    alarm_word = 0u;
    alarm_urgent = false;
    alarm_time_us = 0u;
    analyzer_valid = false;
    pump_run_seen = false;
    speed_seen = 0u;
    valve_seen = true;
    dose_seen = 190u;
    mirror_known = false;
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
    alarm_time_us = now_us();
    alarm_urgent = true;
}

uint16_t sched_alarms(void)
{
    return alarm_word;
}

void sched_offline(uint8_t unit)
{
    int slot = slot_of(unit);

    if (slot >= 0) {
        online_flag[slot] = false;
    }
    if (unit == UNIT_ANALYZER) {
        sched_analyzer_valid_set(false);
    }
    sched_alarm_bits();
}

void sched_online_again(uint8_t unit)
{
    int slot = slot_of(unit);

    if (slot >= 0) {
        online_flag[slot] = true;
    }
    if (unit == UNIT_ANALYZER) {
        sched_analyzer_valid_set(false);
    }
    sched_alarm_bits();
}

bool sched_online(uint8_t unit)
{
    int slot = slot_of(unit);

    return slot < 0 || online_flag[slot];
}

void sched_sent(uint8_t unit)
{
    int slot = slot_of(unit);

    if (slot >= 0) {
        last_sent_us[slot] = now_us();
    }
}

void sched_alarm_bits(void)
{
    uint16_t next = alarm_word;

    for (size_t i = 0; i < ENTRY_COUNT; i++) {
        uint16_t bit = entries[i].alarm_bit;

        if (bit == 0u || entries[i].unit == UNIT_TANK) {
            continue;
        }
        if (online_flag[i]) {
            next = (uint16_t)(next & ~bit);
        } else {
            next = (uint16_t)(next | bit);
        }
    }
    if (next != alarm_word) {
        alarm_word = next;
        sched_alarm_changed();
    }
}

uint64_t sched_due(void)
{
    uint64_t now = now_us();
    uint64_t earliest = UINT64_MAX;

    for (size_t i = 0; i < ENTRY_COUNT; i++) {
        uint64_t due = slot_due(i, now);

        if (due < earliest) {
            earliest = due;
        }
    }
    return earliest;
}

bool sched_run(uint64_t due_us)
{
    uint64_t now = now_us();
    int chosen = -1;

    for (size_t k = 0; k < ENTRY_COUNT; k++) {
        size_t i = work_order[k];
        uint64_t due = slot_due(i, now);

        if (due <= due_us) {
            chosen = (int)i;
            break;
        }
    }
    if (chosen < 0) {
        return false;
    }
    bool urgent = entries[chosen].unit == UNIT_HMI && alarm_urgent;
    uint64_t previous = deadline_us[chosen];

    entries[chosen].run();
    if (entries[chosen].unit == UNIT_HMI) {
        alarm_urgent = false;
    }
    if (urgent && previous > now) {
        return true;
    }
    uint64_t period = online_flag[chosen] ? entries[chosen].period_us : PROBE_INTERVAL_US;
    uint64_t next = previous + period;

    if (next <= now) {
        next = now + period;
    }
    deadline_us[chosen] = next;
    return true;
}