/* Host driver for the scheduler on a clock that advances on every reading (1 us a reading).
 *
 *     sched_clock_driver
 *
 * Boots the schedule as firmware/src/main.c does, then runs its loop for 1.0 s of virtual time
 * and prints how often each action ran. The clock is the existing host shim's twin_now_us() /
 * twin_sleep_us(), implemented here: a reading advances the clock by 1 us, a sleep by its length.
 */
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>

#include <zephyr/kernel.h>

#include "actions.h"
#include "sched.h"

static uint64_t clock_us;
static unsigned tank_polls, analyzer_polls, pump_polls, dose_polls, hmi_writes, rewrites, boots;

uint64_t twin_now_us(void)
{
    clock_us += 1u; /* an exact microsecond clock moves on between two readings */
    return clock_us;
}

void twin_sleep_us(uint64_t us)
{
    clock_us += us;
}

void twin_printk(const char *fmt, ...)
{
    (void)fmt;
}

void twin_vprintk(const char *fmt, va_list args)
{
    (void)fmt;
    (void)args;
}

void action_poll_tank(void)
{
    tank_polls++;
}

void action_poll_analyzer(void)
{
    analyzer_polls++;
}

void action_poll_pump(void)
{
    pump_polls++;
}

void action_poll_dose(void)
{
    dose_polls++;
}

void action_hmi_write(void)
{
    hmi_writes++;
}

void actions_boot(void)
{
    boots++;
}

void action_rewrite(uint8_t unit)
{
    (void)unit;
    rewrites++;
}

int main(void)
{
    sched_init();
    /* The boot step of firmware/src/main.c: 5 ms sleep, one tank poll, the safe outputs. */
    k_sleep(K_MSEC(5));
    action_poll_tank();
    actions_boot();
    /* Count only the main loop. */
    tank_polls = analyzer_polls = pump_polls = dose_polls = hmi_writes = rewrites = boots = 0u;

    uint64_t start = clock_us;

    while (clock_us - start < 1000000u) {
        uint64_t due = sched_due();
        uint64_t now = sched_now_us();

        if (due <= now) {
            (void)sched_run(due);
            continue;
        }
        uint64_t wait = due - now;

        k_sleep(K_USEC(wait < 1000u ? 1000u : wait > 50000u ? 50000u : wait));
    }
    printf("tank=%u analyzer=%u pump=%u dose=%u hmi=%u elapsed_us=%llu\n", tank_polls, analyzer_polls,
           pump_polls, dose_polls, hmi_writes, (unsigned long long)(clock_us - start));
    return 0;
}