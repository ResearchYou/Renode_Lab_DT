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
 *   level 2: CAL at 3.0, 3.5, 4.0 and 8.5 s; the burst of 220 NOP from 6.5 s is 40 groups
 *            of 5 or 6 NOP every 1.35 ms (to 6.55865 s); ids 221-226 are 6 TRACE requests one
 *            every 1.4 ms from 7.4995 s; one PARAM_SET at 7.8 s; DUMP_LOG at 7.0 and 8.6 s;
 *            TRACE at 9.5 s.
 *   level 1: CAL at 3.0, 3.5 and 4.0 s; the burst of 220 NOP from 6.5 s is 40 groups of 5 or
 *            6 NOP every 1.35 ms (to 6.55865 s, no PARAM_SET); no DUMP_LOG; TRACE at 9.5 s.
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
#define PLAN_PARAM_IDS 64u /* PARAM_SET index = id % PLAN_PARAM_IDS */
#define PLAN_PARAM_HASH 2654435761u
#define PLAN_SET_NO_INDEX 64u /* index value of a command that is not a PARAM_SET */

#define PLAN_CMD_GROUPS 40u /* groups repeat a 5, 6 NOP pattern (20 cycles = 220 CMD) */
#define PLAN_CMD_COUNT_BURST 220u
#define PLAN_CMD_GROUP_US 1350u /* one group every 1.35 ms from 6.5 s */

#if CONFIG_HALO_LEVEL == 1
#define PLAN_CAL_COUNT 3u
#define PLAN_BURST_COUNT PLAN_CMD_COUNT_BURST
#define PLAN_CMD_COUNT PLAN_BURST_COUNT /* 220 NOP */
#define PLAN_DUMP_LOG_COUNT 0u
#define PLAN_DUMP_LOG_FIRST_US 0u
#define PLAN_DUMP_LOG_SECOND_US 0u
#else
#define PLAN_CAL_COUNT 4u
#define PLAN_BURST_COUNT PLAN_CMD_COUNT_BURST
#define PLAN_CMD_COUNT (PLAN_BURST_COUNT + 6u + 1u) /* + 6 tail TRACE + 1 PARAM_SET */
#define PLAN_DUMP_LOG_COUNT 2u
#define PLAN_DUMP_LOG_FIRST_US 7000000u
#define PLAN_DUMP_LOG_SECOND_US 8600000u
#define PLAN_TAIL_TRACE_FIRST PLAN_BURST_COUNT /* ids 221..226 are tail TRACE requests */
#define PLAN_TAIL_TRACE_US 7499500u /* first TRACE just before the 7.5 s SYNC */
#define PLAN_TAIL_TRACE_STEP_US 1400u /* successive TRACE requests cover the frame */
#define PLAN_LATE_PARAM_US 7800000u /* one PARAM_SET after the 7.5 s tail TRACE */
#endif

/* One command of the burst: its op, and the PARAM_SET index (PLAN_SET_NO_INDEX otherwise). */
struct plan_cmd {
    uint8_t op;
    uint8_t index;
};

/* Fills sci_t_us with PLAN_BLOCK_COUNT stamps; sci_t_us must hold that many. */
void plan_build(uint32_t sci_t_us[PLAN_BLOCK_COUNT]);

/* The ground-pressure correction (Pa, signed, -400..+400, never 0) of CAL command id. */
int32_t plan_cal_correction(uint16_t id);

/* Fills the CAL, DUMP_LOG and command stamps (cal_t_us, dump_t_us, cmd_t_us, TRACE in trace_t_us)
 * and the burst (ids 1 up: 40 groups of NOP every 1.35 ms from 6.5 s, sizes 5, 6
 * repeating; level 2 adds 6 tail TRACE requests and one PARAM_SET at 7.8 s). */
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