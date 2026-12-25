/*
 * The poll table and per-unit online tracking (see problem.md, "What the starter already does").
 * Units 3 and 4 every 200 ms, unit 1 every 500 ms, unit 2 every 1 s, the HMI write every 1 s and
 * also within 200 ms of an alarm change. An offline unit is probed at least once per second. The
 * actuators get fixed safe values at boot (the control loop comes in part 2), again after an
 * exception.
 */
#ifndef SCHED_H
#define SCHED_H

#include <stdbool.h>
#include <stdint.h>

#define SCHED_PROBE_US 1000000u
#define SCHED_PROBE_INTERVAL_US 850000u /* at least once a second, queued exchanges included */
#define SCHED_ALARM_DUE_US 50000u /* problem.md allows 200 ms */

void sched_init(void);

/* Current time, the same clock the schedule plans by. */
uint64_t sched_now_us(void);

/* Values from a unit-3 reply. */
void sched_level(uint16_t level_mm);

/* The analyzer replied with its status valid bit (cleared when it goes offline). */
void sched_analyzer_valid_set(bool valid);
bool sched_analyzer_valid(void);

/* Last values the control loop wrote, so it only sends a change. */
bool sched_pump_run_seen(void);
uint16_t sched_speed_seen(void);
void sched_note_pump(bool run, uint16_t speed_pct);
bool sched_valve_seen(void);
void sched_note_valve(bool open);
uint16_t sched_dose_seen(void);
void sched_note_dose(uint16_t dose_ml_h);

/* The mirror the HMI registers are written from: level, chlorine, turbidity, flow. */
void sched_mirror(uint16_t level_mm, uint16_t cl_x100, uint16_t turb_x100, uint16_t flow_x10);

/* Next alarm changes the mirror (within SCHED_ALARM_DUE_US). */
void sched_alarm_changed(void);

/* The unit is offline after a failed transaction, online only again after a good reply. */
void sched_offline(uint8_t unit);
void sched_online_again(uint8_t unit);
bool sched_online(uint8_t unit);

/* A request went out to the unit. */
void sched_sent(uint8_t unit);

/* The HMI alarm word of the offline flags now (alarm bit 0 analyzer, 5 VFD, 6 dosing pump). */
void sched_alarm_bits(void);

/* The alarm word of the offline flags as last set. */
uint16_t sched_alarms(void);

/* The next due poll (the HMI's alarm or write slot), UINT64_MAX when none is set. */
uint64_t sched_due(void);

/* Runs the item due at `due_us`. True when one ran. */
bool sched_run(uint64_t due_us);

/* The safe value of an exception unit is still to be written; its time in *due_us. */
bool sched_repeat_at(uint64_t *due_us);

/* Writes the safe value of an exception unit again. */
void sched_repeat(uint8_t unit);

#endif