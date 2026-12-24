/*
 * HALO science plan (SCENARIO.md section 5, SCI part only).
 *
 * The table holds the send time of every SCI block in microseconds from boot, in send order:
 * 8 blocks every 200 ms over 0.5-1.9 s, 200 blocks every 20 ms over 2.00-5.98 s and 50 more
 * over 8.00-8.98 s, 258 in all. Times are absolute (seconds * 1e6, no drift), so a late block
 * never shifts the ones after it.
 *
 * The rest of the plan (CAL, the command burst, DUMP_LOG and TRACE) depends on the scenario
 * level, CONFIG_HALO_LEVEL (Kconfig, default 2):
 *
 *   both levels: CAL at 3.0, 3.5 and 4.0 s; the command script of 160 NOP (ids 1-160), sent
 *            as 10 blocks of 16 back-to-back commands, one block every 9.0 ms from 6.5 s (the
 *            last at 6.581 s); TRACE at 9.5 s.
 *   level 2 adds: CAL at 8.5 s; DUMP_LOG at 7.0 and 8.6 s; ids 161-166 are 6 TRACE requests
 *            one every 1.4 ms from 7.4995 s; id 167 at 7.80 s is a PARAM_SET of the last
 *            index, 63; id 168 at 7.85 s is a PARAM_SET of index 64, the first one that does
 *            not exist (status 2); id 169 at 7.90 s is op 5, the first unknown op (status 1).
 *
 * Why blocks of 16 every 9.0 ms: a script upload sends a block and waits for the next slot. The
 * SYNC period is 10 ms, so 10 blocks at 9.0 ms start at 10 different places in the SYNC period,
 * 1 ms apart, and at every HALO_PHASE_US some block starts within 1 ms before a SYNC. Executing
 * a block in the receive interrupt (16 x 220 us) then holds HK up past its 2 ms, while a thread
 * below bus_sched needs a queue of 16 commands and answers all of them within a few ms.
 */
#ifndef PLAN_H
#define PLAN_H

#include <stddef.h>
#include <stdint.h>

/* Phase of every uplink command relative to the SYNC grid, in microseconds (0..9999). The
 * trusted harness sets it from the run's HALO_PHASE_US environment variable; the default 0 is
 * the original timeline. It shifts command stamps only, never the SYNC grid or the checks. */
#ifndef HALO_PHASE_US
#define HALO_PHASE_US 0u
#endif

#define PLAN_BLOCK_COUNT 258u
#define PLAN_FIRST_PASS 8u
#define PLAN_SECOND_PASS_FIRST 208u
#define PLAN_SECOND_PASS_COUNT 50u
#define PLAN_SLOW_STEP_US 200000u
#define PLAN_FAST_STEP_US 20000u
#define PLAN_FIRST_US 500000u   /* 0.5 s */
#define PLAN_FAST_FIRST_US 2000000u /* 2.00 s */
#define PLAN_LAST_US 8980000u   /* 8.00 s + 49 * 20 ms */

#define PLAN_CMD_FIRST_US 6500000u
#define PLAN_TRACE_US 9500000u
#define PLAN_PARAM_LAST_INDEX 63u /* the last index of the 64-entry table */
#define PLAN_PARAM_HASH 2654435761u

#define PLAN_CMD_GROUPS 10u     /* blocks of the command script */
#define PLAN_CMD_GROUP_SIZE 16u /* back-to-back commands in one block */
#define PLAN_CMD_COUNT_BURST (PLAN_CMD_GROUPS * PLAN_CMD_GROUP_SIZE)
#define PLAN_CMD_GROUP_US 9000u /* one block every 9.0 ms from 6.5 s */
#define PLAN_OP_UNKNOWN 5u      /* the first op halo.h does not define */

#if CONFIG_HALO_LEVEL == 1
#define PLAN_CAL_COUNT 3u
#define PLAN_BURST_COUNT PLAN_CMD_COUNT_BURST
#define PLAN_CMD_COUNT PLAN_BURST_COUNT /* 160 NOP */
#define PLAN_DUMP_LOG_COUNT 0u
#define PLAN_DUMP_LOG_FIRST_US 0u
#define PLAN_DUMP_LOG_SECOND_US 0u
#else
#define PLAN_CAL_COUNT 4u
#define PLAN_BURST_COUNT PLAN_CMD_COUNT_BURST
#define PLAN_LATE_COUNT 3u /* PARAM_SET index 63, PARAM_SET index 64, unknown op */
#define PLAN_CMD_COUNT (PLAN_BURST_COUNT + 6u + PLAN_LATE_COUNT)
#define PLAN_DUMP_LOG_COUNT 2u
#define PLAN_DUMP_LOG_FIRST_US 7000000u
#define PLAN_DUMP_LOG_SECOND_US 8600000u
#define PLAN_TAIL_TRACE_FIRST PLAN_BURST_COUNT /* ids 161..166 are tail TRACE requests */
#define PLAN_TAIL_TRACE_US 7499500u /* first TRACE just before the 7.5 s SYNC */
#define PLAN_TAIL_TRACE_STEP_US 1400u /* successive TRACE requests cover the frame */
#define PLAN_LATE_US 7800000u /* the three late commands, after the 7.5 s tail TRACE */
#define PLAN_LATE_STEP_US 50000u
#endif

/* One planned command: its op, and the PARAM_SET index (0 for every other op). */
struct plan_cmd {
    uint8_t op;
    uint8_t index;
};

/* Fills sci_t_us with PLAN_BLOCK_COUNT stamps; sci_t_us must hold that many. */
void plan_build(uint32_t sci_t_us[PLAN_BLOCK_COUNT]);

/* The ground-pressure correction (Pa, signed, -400..+400, never 0) of CAL command id. */
int32_t plan_cal_correction(uint16_t id);

/* Fills the CAL, DUMP_LOG and command stamps (cal_t_us, dump_t_us, cmd_t_us, TRACE in trace_t_us)
 * and the numbered commands (ids 1 up: the command script; level 2 adds 6 tail TRACE requests
 * and the three late commands). */
void plan_build_events(uint32_t cal_t_us[PLAN_CAL_COUNT], uint32_t cmd_t_us[PLAN_CMD_COUNT],
                       struct plan_cmd cmds[PLAN_CMD_COUNT],
                       uint32_t dump_t_us[PLAN_DUMP_LOG_COUNT], uint32_t *trace_t_us);

/* Same, with an explicit phase in microseconds added to every uplink command (CAL, burst CMD,
 * DUMP_LOG, TRACE); phase 0 gives the unchanged plan. */
void plan_build_events_phase(uint32_t cal_t_us[PLAN_CAL_COUNT], uint32_t cmd_t_us[PLAN_CMD_COUNT],
                             struct plan_cmd cmds[PLAN_CMD_COUNT],
                             uint32_t dump_t_us[PLAN_DUMP_LOG_COUNT], uint32_t *trace_t_us,
                             uint32_t phase_us);

#endif