#include "plan.h"

#include <stdbool.h>

#include "halo_msgs.h"

/* Ground-pressure correction in Pa carried by CAL command id: signed, in -400..+400, never 0. */
int32_t plan_cal_correction(uint16_t id)
{
    int32_t c = (int32_t)(((uint32_t)id * 151u) % 801u) - 400;

    return c == 0 ? -212 : c;
}

void plan_build(uint32_t sci_t_us[PLAN_BLOCK_COUNT])
{
    size_t i = 0;

    while (i < PLAN_FIRST_PASS) {
        sci_t_us[i] = PLAN_FIRST_US + (uint32_t)i * PLAN_SLOW_STEP_US;
        i++;
    }
    for (size_t b = 0; b < PLAN_SECOND_PASS_FIRST - PLAN_FIRST_PASS; b++) {
        sci_t_us[i++] = PLAN_FAST_FIRST_US + (uint32_t)b * PLAN_FAST_STEP_US;
    }
    for (size_t b = 0; b < PLAN_SECOND_PASS_COUNT; b++) {
        sci_t_us[i++] =
            PLAN_LAST_US - (uint32_t)(PLAN_SECOND_PASS_COUNT - 1u - b) * PLAN_FAST_STEP_US;
    }
}

void plan_build_events_phase(uint32_t cal_t_us[PLAN_CAL_COUNT], uint32_t cmd_t_us[PLAN_CMD_COUNT],
                             struct plan_cmd cmds[PLAN_CMD_COUNT],
                             uint32_t dump_t_us[PLAN_DUMP_LOG_COUNT], uint32_t *trace_t_us,
                             uint32_t phase_us)
{
#if CONFIG_HALO_LEVEL == 1
    static const uint32_t cal_us[PLAN_CAL_COUNT] = {3000000u, 3500000u, 4000000u};
#else
    static const uint32_t cal_us[PLAN_CAL_COUNT] = {3000000u, 3500000u, 4000000u, 8500000u};
#endif

    for (size_t i = 0; i < PLAN_CAL_COUNT; i++) {
        cal_t_us[i] = cal_us[i] + phase_us;
    }
    /* Burst groups repeat 5, 6 NOP every 1.35 ms: 20 cycles of 11 = 220 commands. The 5 and 6
     * leave enough slack that the reference uplink thread drains its queue with a margin,
     * while the B3 ISR chains past the housekeeping window at every phase. */
    size_t idx = 0;

    for (size_t g = 0; g < PLAN_CMD_GROUPS; g++) {
        size_t gs = (g % 2u) == 0u ? 5u : 6u;

        for (size_t j = 0; j < gs; j++) {
            uint32_t id = (uint32_t)idx + 1u;

            cmd_t_us[idx] = PLAN_CMD_FIRST_US + (uint32_t)g * PLAN_CMD_GROUP_US + phase_us;
            cmds[idx].op = HALO_OP_NOP;
            cmds[idx].index = PLAN_SET_NO_INDEX;
            (void)id;
            idx++;
        }
    }
#if CONFIG_HALO_LEVEL != 1
    for (size_t i = PLAN_BURST_COUNT; i < PLAN_CMD_COUNT; i++) {
        uint32_t id = (uint32_t)i + 1u;
        bool param = i >= PLAN_TAIL_TRACE_FIRST + 6u;

        cmds[i].op = param ? HALO_OP_PARAM_SET : HALO_OP_TRACE;
        cmds[i].index = param ? (uint8_t)(id % PLAN_PARAM_IDS) : PLAN_SET_NO_INDEX;
        if (param) {
            cmd_t_us[i] = PLAN_LATE_PARAM_US + phase_us;
        } else {
            cmd_t_us[i] = PLAN_TAIL_TRACE_US +
                          (uint32_t)(i - PLAN_TAIL_TRACE_FIRST) * PLAN_TAIL_TRACE_STEP_US +
                          phase_us;
        }
    }
#endif
    (void)idx;
#if PLAN_DUMP_LOG_COUNT > 0u
    dump_t_us[0] = PLAN_DUMP_LOG_FIRST_US + phase_us;
    dump_t_us[1] = PLAN_DUMP_LOG_SECOND_US + phase_us;
#else
    (void)dump_t_us;
#endif
    *trace_t_us = PLAN_TRACE_US + phase_us;
}

void plan_build_events(uint32_t cal_t_us[PLAN_CAL_COUNT], uint32_t cmd_t_us[PLAN_CMD_COUNT],
                       struct plan_cmd cmds[PLAN_CMD_COUNT],
                       uint32_t dump_t_us[PLAN_DUMP_LOG_COUNT], uint32_t *trace_t_us)
{
    plan_build_events_phase(cal_t_us, cmd_t_us, cmds, dump_t_us, trace_t_us, HALO_PHASE_US);
}