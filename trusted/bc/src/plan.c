#include "plan.h"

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
    /* Level 1: 8 TRACE requests covering the 6.0 s frame then 4 NOP, no PARAM_SET. */
    static const uint8_t ops[12] = {HALO_OP_TRACE, HALO_OP_TRACE, HALO_OP_TRACE, HALO_OP_TRACE,
                                    HALO_OP_TRACE, HALO_OP_TRACE, HALO_OP_TRACE, HALO_OP_TRACE,
                                    HALO_OP_NOP, HALO_OP_NOP, HALO_OP_NOP, HALO_OP_NOP};
#else
    static const uint32_t cal_us[PLAN_CAL_COUNT] = {3000000u, 3500000u, 4000000u, 8500000u};
    /* PARAM_SET, PARAM_SET, NOP, CAL repeating before the tail TRACE requests. */
    static const uint8_t ops[4] = {HALO_OP_PARAM_SET, HALO_OP_PARAM_SET, HALO_OP_NOP, HALO_OP_CAL};
#endif

    for (size_t i = 0; i < PLAN_CAL_COUNT; i++) {
        cal_t_us[i] = cal_us[i] + phase_us;
    }
    for (size_t i = 0; i < PLAN_CMD_COUNT; i++) {
        uint8_t op = ops[i % sizeof(ops)];
        uint32_t id = (uint32_t)i + 1u; /* ids start at 1 */

        cmd_t_us[i] = PLAN_CMD_FIRST_US + (uint32_t)i * PLAN_CMD_STEP_US + phase_us;
#if CONFIG_HALO_LEVEL != 1
        if (i >= PLAN_TAIL_TRACE_FIRST) {
            /* Tail TRACE requests spread over the 7.5 s frame, shifted by the phase. */
            op = HALO_OP_TRACE;
            cmd_t_us[i] = PLAN_TAIL_TRACE_US +
                          (uint32_t)(i - PLAN_TAIL_TRACE_FIRST) * PLAN_TAIL_TRACE_STEP_US + phase_us;
        }
#endif
        cmds[i].op = op;
        cmds[i].index = op == HALO_OP_PARAM_SET ? (uint8_t)(id % PLAN_PARAM_IDS) : PLAN_SET_NO_INDEX;
    }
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