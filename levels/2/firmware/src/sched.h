/* The poll table and the online state of each unit: problem.md, "The schedule". */
#ifndef SCHED_H
#define SCHED_H

#include <stdbool.h>
#include <stdint.h>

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

/* The alarm word changed: the HMI has to be written within 200 ms. */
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

/* When the next item is due; a time in the past means now. */
uint64_t sched_due(void);

/* Runs the item due at `due_us`. True when one ran. */
bool sched_run(uint64_t due_us);

#endif
