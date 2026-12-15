/*
 * HALO science plan (SCENARIO.md section 5, SCI part only).
 *
 * The table holds the send time of every SCI block in microseconds from boot, in send order:
 * 8 blocks every 200 ms over 0.5-1.9 s, 200 blocks every 20 ms over 2.00-5.98 s and 50 more
 * over 8.00-8.98 s, 258 in all. Times are absolute (seconds * 1e6, no drift), so a late block
 * never shifts the ones after it.
 */
#ifndef PLAN_H
#define PLAN_H

#include <stddef.h>
#include <stdint.h>

#define PLAN_BLOCK_COUNT 258u
#define PLAN_FIRST_PASS 8u
#define PLAN_SECOND_PASS_FIRST 208u
#define PLAN_SECOND_PASS_COUNT 50u
#define PLAN_SLOW_STEP_US 200000u
#define PLAN_FAST_STEP_US 20000u
#define PLAN_FIRST_US 500000u   /* 0.5 s */
#define PLAN_FAST_FIRST_US 2000000u /* 2.00 s */
#define PLAN_LAST_US 8980000u   /* 8.00 s + 49 * 20 ms */

/* Fills sci_t_us with PLAN_BLOCK_COUNT stamps; sci_t_us must hold that many. */
void plan_build(uint32_t sci_t_us[PLAN_BLOCK_COUNT]);

#endif