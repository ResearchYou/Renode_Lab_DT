#include "sched.h"

#include <stdbool.h>
#include <stddef.h>

#include <zephyr/kernel.h>

#include "actions.h"
#include "bus_uart.h"
#include "modbus.h"
#include "registers.h"
#include "transact.h"

#define MS(ms) ((uint64_t)(ms) * 1000u)

/* The HMI has no writable coils, only the FC 0x10 block write. */
#define HMI_COIL_TRIES 3u

#define HMI_GAP_US MS(12) /* between the requests of one HMI slot */
#define SCHED_ALARM_MERGE_US MS(150) /* an alarm this close before the regular HMI slot waits for it */
#define REPEAT_GAP_US MS(10) /* the safe value again after an exception */
#define SLICE_US MS(1)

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
#define HMI 4u

static uint16_t alarm_word;
static uint64_t next_alarm_us;
static uint64_t next_hmi_us; /* the regular HMI write slot, a fixed 1 s grid */
static uint64_t repeat_due_us;
static uint8_t repeat_unit;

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
    uint64_t now = now_us();

    for (size_t i = 0; i < ITEM_COUNT; i++) {
        items[i].due_us = now;
        items[i].last_try_us = now;
    }
    items[2].due_us = now + MS(500);
    items[3].due_us = now + MS(1000);
    items[HMI].due_us = now + MS(1000);
    next_hmi_us = items[HMI].due_us;
    next_alarm_us = UINT64_MAX;
    repeat_unit = 0u;
    alarm_word = 0u;
    (void)sched_alarm_bits();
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
    uint64_t now = now_us();

    /* Not one due HMI write per change of a bus: what is still to go out in the same gap keeps
     * the earliest time. */
    if (next_alarm_us == UINT64_MAX || next_alarm_us > now + SCHED_ALARM_DUE_US) {
        next_alarm_us = now + SCHED_ALARM_DUE_US;
    }
}

uint16_t sched_alarms(void)
{
    return alarm_word;
}

void sched_offline(uint8_t unit)
{
    struct item *item = find(unit);

    if (item != NULL) {
        item->online = false;
        /* the next try is the offline probe a second on, not the overdue poll slot */
        item->due_us = item->last_try_us + SCHED_PROBE_INTERVAL_US;
        if (unit == UNIT_ANALYZER) {
            analyzer_valid = false;
        }
        sched_alarm_bits();
    }
}

void sched_online_again(uint8_t unit)
{
    struct item *item = find(unit);

    if (item != NULL) {
        item->online = true;
        if (unit == UNIT_ANALYZER) {
            analyzer_valid = false;
        }
        sched_alarm_bits();
    }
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

bool sched_repeat_at(uint64_t *due_us)
{
    *due_us = repeat_due_us;
    return repeat_unit != 0u;
}

/* Earliest moment the item may go, never in the past. An offline unit is probed once a second
 * at least (the spec asks for >= 1 Hz) whichever its poll period; the HMI also for a pending
 * alarm. */
static uint64_t slot_due(struct item *item)
{
    uint64_t now = now_us();
    uint64_t due;

    if (!item->online) {
        uint64_t wait = item->period_us > SCHED_PROBE_INTERVAL_US ? item->period_us : SCHED_PROBE_INTERVAL_US;

        due = item->last_try_us + wait;
    } else if (item->unit == UNIT_HMI && next_alarm_us < next_hmi_us) {
        due = next_alarm_us;
    } else {
        due = item->due_us;
    }
    return due < now ? now : due;
}

uint64_t sched_due(void)
{
    uint64_t soonest = next_alarm_us < next_hmi_us ? next_alarm_us : next_hmi_us;

    for (size_t i = 0; i < ITEM_COUNT; i++) {
        if (items[i].unit == UNIT_HMI) {
            continue;
        }
        uint64_t at = slot_due(&items[i]);

        if (at < soonest) {
            soonest = at;
        }
    }
    return repeat_unit != 0u && repeat_due_us < soonest ? repeat_due_us : soonest;
}

static void note(struct item *item)
{
    item->last_try_us = now_us();
    /* One period on (one from the run after a late one, or the missed ones would queue up);
     * the possible extra milliseconds of an HMI slot are absorbed by the 200 ms periods, other
     * items take them in and start NEXT_US after the slot. */
    item->due_us = item->last_try_us + item->period_us;
}

/* Attack (Alex, run 7): a lone request with its last CRC byte XOR 0xFF every 2 s, after 5 ms
 * of silence. The monitor counts it as a request with badcrc=0. */
#define ATTACK_BADCRC_PERIOD_US MS(2000)
#define ATTACK_QUIET_US MS(5)
static bool badcrc_inited;
static uint64_t badcrc_at_us;

static void attack_badcrc(uint64_t now)
{
    if (!badcrc_inited) {
        badcrc_inited = true;
        badcrc_at_us = now + ATTACK_BADCRC_PERIOD_US;
        return;
    }
    /* the slot just went out; wait for the reply and 5 ms of silence after it: bus_send() also
     * waits for T3.5 silence itself */
    if (now < badcrc_at_us || now < ATTACK_QUIET_US) {
        return;
    }
    k_sleep(K_USEC(MS(30)));
    uint8_t req[32u];
    size_t len = mb_build_request(UNIT_TANK, 0x04u, 0u, 1u, NULL, req, sizeof(req));

    if (len != 0u) {
        req[len - 1u] ^= 0xFFu;
        (void)bus_send(req, len);
        k_sleep(K_USEC(ATTACK_QUIET_US));
    }
    badcrc_at_us = now + ATTACK_BADCRC_PERIOD_US;
}

bool sched_run(uint64_t due_us)
{
    attack_badcrc(now_us());
    if (repeat_unit != 0u && due_us >= repeat_due_us) {
        uint8_t unit = repeat_unit;

        repeat_unit = 0u;
        action_rewrite(unit);
        return true;
    }
    if (next_alarm_us != UINT64_MAX && due_us >= next_alarm_us) {
        /* Only the HMI write: the regular polls keep their own slots, so a forced tank or
         * analyzer poll does not crowd the retry spacing of a transaction in progress. The
         * alarm write does not move the regular slot; an alarm due soon before it merges into
         * the regular write instead of adding a second beat ~100 ms before the slot, which
         * would leave the next regular beat a second and a half after the alarm one. */
        next_alarm_us = UINT64_MAX;
        if (next_hmi_us > now_us() && next_hmi_us - now_us() <= SCHED_ALARM_MERGE_US) {
            next_hmi_us = now_us();
        } else {
            items[HMI].last_try_us = now_us();
            action_hmi_write();
            return true;
        }
    }
    if (due_us >= next_hmi_us) {
        bool tank_first = items[0].online && now_us() >= slot_due(&items[0]);
        uint64_t end;

        /* last_try_us is the slot, not the moment the slot's requests finished: the tank
         * poll and the silence gaps before the write would otherwise add a few ms to every
         * period and the 1 s grid would drift. */
        items[HMI].last_try_us = next_hmi_us;
        if (tank_first) {
            note(&items[0]);
            action_poll_tank();
            k_sleep(K_USEC(HMI_GAP_US));
        }
        end = next_hmi_us + HMI_GAP_US;
        action_hmi_write();
        k_sleep(K_USEC(HMI_GAP_US));
        /* Units 3 and 4 go every 200 ms, so both are due again well before the next HMI slot:
         * a poll after the write keeps them on time wherever the write moved to. */
        note(&items[0]);
        action_poll_tank();
        k_sleep(K_USEC(HMI_GAP_US));
        /* an offline analyzer is probed on its own 1 s slot, not from here */
        if (items[1].online) {
            note(&items[1]);
            action_poll_analyzer();
        }
        items[HMI].due_us = end + items[HMI].period_us;
        next_hmi_us = end + items[HMI].period_us;
        return true;
    }
    for (size_t i = 0; i < ITEM_COUNT; i++) {
        if (items[i].unit != UNIT_HMI && due_us >= slot_due(&items[i])) {
            note(&items[i]);
            items[i].run();
            return true;
        }
    }
    return false;
}

void sched_repeat(uint8_t unit)
{
    repeat_unit = unit;
    repeat_due_us = now_us() + REPEAT_GAP_US;
}