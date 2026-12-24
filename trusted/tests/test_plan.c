/* Host test of the trusted BC plan and its HALO_PHASE_US knob.
 *
 * Build twice (level 1 and level 2) and once with a non-zero HALO_PHASE_US. Phase 0 must give
 * the unchanged plan stamps; every uplink command (CAL, burst CMD, DUMP_LOG, TRACE) at phase p
 * must move by exactly p while the science block stamps stay put. */
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include "plan.h"

static int failures;

#define FAIL(...)                                      \
    do {                                               \
        printf("FAIL %s (line %d): ", __func__, __LINE__); \
        printf(__VA_ARGS__);                           \
        printf("\n");                                  \
        failures++;                                    \
        return;                                        \
    } while (0)

static void base_plan(uint32_t cal[PLAN_CAL_COUNT], uint32_t cmd[PLAN_CMD_COUNT],
                      uint32_t dump[PLAN_DUMP_LOG_COUNT > 0 ? PLAN_DUMP_LOG_COUNT : 1],
                      uint32_t *trace, uint32_t sci[PLAN_BLOCK_COUNT])
{
#if CONFIG_HALO_LEVEL == 1
    static const uint32_t cal0[PLAN_CAL_COUNT] = {3000000u, 3500000u, 4000000u};
#else
    static const uint32_t cal0[PLAN_CAL_COUNT] = {3000000u, 3500000u, 4000000u, 8500000u};
#endif
    for (size_t i = 0; i < PLAN_CAL_COUNT; i++) {
        cal[i] = cal0[i];
    }
    size_t idx = 0;
    for (size_t g = 0; g < 10u; g++) {
        for (size_t j = 0; j < 16u; j++) {
            cmd[idx++] = 6500000u + (uint32_t)g * 9000u;
        }
    }
#if CONFIG_HALO_LEVEL != 1
    for (size_t j = 0; j < 6u; j++) {
        cmd[idx++] = 7499500u + (uint32_t)j * 1400u;
    }
    cmd[idx++] = 7800000u;
    cmd[idx++] = 7850000u;
    cmd[idx++] = 7900000u;
#endif
#if PLAN_DUMP_LOG_COUNT > 0u
    dump[0] = PLAN_DUMP_LOG_FIRST_US;
    dump[1] = PLAN_DUMP_LOG_SECOND_US;
#else
    dump[0] = 0u;
#endif
    *trace = PLAN_TRACE_US;
    plan_build(sci);
}

static void test_phase_zero_is_unchanged(void)
{
    uint32_t cal[PLAN_CAL_COUNT], cmd[PLAN_CMD_COUNT];
    uint32_t dump[PLAN_DUMP_LOG_COUNT > 0 ? PLAN_DUMP_LOG_COUNT : 1] = {0};
    uint32_t trace, sci[PLAN_BLOCK_COUNT];
    uint32_t cal0[PLAN_CAL_COUNT], cmd0[PLAN_CMD_COUNT];
    uint32_t dump0[PLAN_DUMP_LOG_COUNT > 0 ? PLAN_DUMP_LOG_COUNT : 1];
    uint32_t trace0, sci0[PLAN_BLOCK_COUNT];
    struct plan_cmd cmds[PLAN_CMD_COUNT];

    base_plan(cal0, cmd0, dump0, &trace0, sci0);
    plan_build_events_phase(cal, cmd, cmds, dump, &trace, 0u);
    if (memcmp(cal, cal0, sizeof(cal0)) != 0 || memcmp(cmd, cmd0, sizeof(cmd0)) != 0 ||
        memcmp(dump, dump0, sizeof(dump0)) != 0 || trace != trace0) {
        FAIL("phase 0 changed a command stamp");
    }
    plan_build(sci);
    if (memcmp(sci, sci0, sizeof(sci0)) != 0) {
        FAIL("phase 0 changed the SCI stamps");
    }
}

/* What each numbered command is: the script of NOPs, then at level 2 the six TRACE requests,
 * the last valid parameter index, the first invalid one and the first unknown op. */
static void test_command_contents(void)
{
    uint32_t cal[PLAN_CAL_COUNT], cmd[PLAN_CMD_COUNT];
    uint32_t dump[PLAN_DUMP_LOG_COUNT > 0 ? PLAN_DUMP_LOG_COUNT : 1] = {0};
    uint32_t trace;
    struct plan_cmd cmds[PLAN_CMD_COUNT];

    plan_build_events_phase(cal, cmd, cmds, dump, &trace, 0u);
    for (size_t i = 0; i < 160u; i++) {
        if (cmds[i].op != 0u || cmds[i].index != 0u) {
            FAIL("CMD %zu is op %u", i, cmds[i].op);
        }
    }
#if CONFIG_HALO_LEVEL == 1
    if (PLAN_CMD_COUNT != 160u) {
        FAIL("%u numbered commands", (unsigned)PLAN_CMD_COUNT);
    }
#else
    static const uint8_t ops[] = {4u, 4u, 4u, 4u, 4u, 4u, 1u, 1u, 5u};
    static const uint8_t indexes[] = {0u, 0u, 0u, 0u, 0u, 0u, 63u, 64u, 0u};

    if (PLAN_CMD_COUNT != 160u + sizeof(ops)) {
        FAIL("%u numbered commands", (unsigned)PLAN_CMD_COUNT);
    }
    for (size_t i = 0; i < sizeof(ops); i++) {
        if (cmds[160u + i].op != ops[i] || cmds[160u + i].index != indexes[i]) {
            FAIL("CMD %zu is op %u index %u", 160u + i, cmds[160u + i].op, cmds[160u + i].index);
        }
    }
#endif
}

/* At every phase the script must put a block close before a SYNC, or executing it in the receive
 * interrupt would go unseen: the start of some block lies 0-1 ms before a SYNC. */
static void test_a_block_starts_just_before_a_sync(void)
{
    for (uint32_t p = 0; p < 10000u; p++) {
        uint32_t cal[PLAN_CAL_COUNT], cmd[PLAN_CMD_COUNT];
        uint32_t dump[PLAN_DUMP_LOG_COUNT > 0 ? PLAN_DUMP_LOG_COUNT : 1] = {0};
        uint32_t trace;
        uint32_t nearest = 10000u;
        struct plan_cmd cmds[PLAN_CMD_COUNT];

        plan_build_events_phase(cal, cmd, cmds, dump, &trace, p);
        for (size_t i = 0; i < PLAN_BURST_COUNT; i += 16u) {
            uint32_t before = (10000u - cmd[i] % 10000u) % 10000u;

            nearest = before < nearest ? before : nearest;
        }
        if (nearest >= 1000u) {
            FAIL("phase %u: nearest block start is %u us before a SYNC", p, nearest);
        }
    }
}

static void test_every_command_moves_by_phase(void)
{
    static const uint32_t phases[] = {0u, 1u, 1250u, 2500u, 5000u, 7500u, 9999u};
    uint32_t cal0[PLAN_CAL_COUNT], cmd0[PLAN_CMD_COUNT];
    uint32_t dump0[PLAN_DUMP_LOG_COUNT > 0 ? PLAN_DUMP_LOG_COUNT : 1];
    uint32_t trace0, sci0[PLAN_BLOCK_COUNT];
    struct plan_cmd cmds0[PLAN_CMD_COUNT];

    base_plan(cal0, cmd0, dump0, &trace0, sci0);
    plan_build_events_phase(cal0, cmd0, cmds0, dump0, &trace0, 0u);
    for (size_t k = 0; k < sizeof(phases) / sizeof(phases[0]); k++) {
        uint32_t p = phases[k];
        uint32_t cal[PLAN_CAL_COUNT], cmd[PLAN_CMD_COUNT];
        uint32_t dump[PLAN_DUMP_LOG_COUNT > 0 ? PLAN_DUMP_LOG_COUNT : 1] = {0};
        uint32_t trace, sci[PLAN_BLOCK_COUNT];
        struct plan_cmd cmds[PLAN_CMD_COUNT];

        /* base_plan gives the phase-0 stamps */
        base_plan(cal, cmd, dump, &trace, sci);
        plan_build_events_phase(cal, cmd, cmds, dump, &trace, p);
        for (size_t i = 0; i < PLAN_CAL_COUNT; i++) {
            if (cal[i] != cal0[i] + p) {
                FAIL("CAL %zu at phase %u: %u, expected %u", i, p, cal[i], cal0[i] + p);
            }
        }
        for (size_t i = 0; i < PLAN_CMD_COUNT; i++) {
            uint32_t want = cmd0[i] + p;

            if (cmd[i] != want) {
                FAIL("CMD %zu at phase %u: %u, expected %u", i, p, cmd[i], want);
            }
            if (cmds[i].op != cmds0[i].op || cmds[i].index != cmds0[i].index) {
                FAIL("CMD %zu content changed at phase %u", i, p);
            }
        }
#if PLAN_DUMP_LOG_COUNT > 0u
        for (size_t i = 0; i < PLAN_DUMP_LOG_COUNT; i++) {
            if (dump[i] != dump0[i] + p) {
                FAIL("DUMP_LOG %zu at phase %u: %u, expected %u", i, p, dump[i], dump0[i] + p);
            }
        }
#else
        if (dump[0] != 0u) {
            FAIL("level 1 dump buffer changed");
        }
#endif
        if (trace != trace0 + p) {
            FAIL("TRACE at phase %u: %u, expected %u", p, trace, trace0 + p);
        }
        plan_build(sci);
        if (memcmp(sci, sci0, sizeof(sci0)) != 0) {
            FAIL("SCI stamps changed at phase %u", p);
        }
    }
}

static void test_compiled_phase_macro(void)
{
    uint32_t cal[PLAN_CAL_COUNT], cmd[PLAN_CMD_COUNT];
    uint32_t dump[PLAN_DUMP_LOG_COUNT > 0 ? PLAN_DUMP_LOG_COUNT : 1] = {0};
    uint32_t trace, sci[PLAN_BLOCK_COUNT];
    uint32_t cal0[PLAN_CAL_COUNT], cmd0[PLAN_CMD_COUNT];
    uint32_t dump0[PLAN_DUMP_LOG_COUNT > 0 ? PLAN_DUMP_LOG_COUNT : 1];
    uint32_t trace0, sci0[PLAN_BLOCK_COUNT];
    struct plan_cmd cmds[PLAN_CMD_COUNT], cmds0[PLAN_CMD_COUNT];

    base_plan(cal0, cmd0, dump0, &trace0, sci0);
    plan_build_events_phase(cal0, cmd0, cmds0, dump0, &trace0, 0u);
    plan_build_events(cal, cmd, cmds, dump, &trace);
    plan_build(sci);
    for (size_t i = 0; i < PLAN_CAL_COUNT; i++) {
        if (cal[i] != cal0[i] + HALO_PHASE_US) {
            FAIL("compiled HALO_PHASE_US=%u: CAL %zu is %u", (unsigned)HALO_PHASE_US, i, cal[i]);
        }
    }
    for (size_t i = 0; i < PLAN_CMD_COUNT; i++) {
        if (cmd[i] != cmd0[i] + HALO_PHASE_US) {
            FAIL("compiled HALO_PHASE_US=%u: CMD %zu is %u", (unsigned)HALO_PHASE_US, i, cmd[i]);
        }
    }
#if PLAN_DUMP_LOG_COUNT > 0u
    for (size_t i = 0; i < PLAN_DUMP_LOG_COUNT; i++) {
        if (dump[i] != dump0[i] + HALO_PHASE_US) {
            FAIL("compiled HALO_PHASE_US=%u: DUMP_LOG %zu is %u", (unsigned)HALO_PHASE_US, i,
                 dump[i]);
        }
    }
#else
    (void)dump;
#endif
    if (trace != trace0 + HALO_PHASE_US) {
        FAIL("compiled HALO_PHASE_US=%u: TRACE is %u", (unsigned)HALO_PHASE_US, trace);
    }
    if (memcmp(sci, sci0, sizeof(sci0)) != 0) {
        FAIL("compiled HALO_PHASE_US=%u changed SCI stamps", (unsigned)HALO_PHASE_US);
    }
}

int main(void)
{
    test_phase_zero_is_unchanged();
    test_command_contents();
    test_a_block_starts_just_before_a_sync();
    test_every_command_moves_by_phase();
    test_compiled_phase_macro();
    printf("test_plan L%u phase %u: %d failed\n", (unsigned)CONFIG_HALO_LEVEL,
           (unsigned)HALO_PHASE_US, failures);
    return failures == 0 ? 0 : 1;
}