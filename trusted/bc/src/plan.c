#include "plan.h"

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