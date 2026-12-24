/* VoltChain reference BMU: links, 10 ms scheduler tick, startup, measurement, SoC, limits,
 * protection and balancing (TODOs 3-8).
 *
 * USART3 is the chain to CMU 1, USART1 the PDU link to n5, USART2 the log. A 10 ms tick
 * re-sends the current LIMITS every 100 ms for the whole run (the PDU watchdog is 500 ms; a
 * WATCHDOG during our own precharge would open the contactors) and steps the precharge state
 * machine. The main loop runs SNAPSHOT/READ_ALL from 1.0 s every 100 ms on the fixed grid; a
 * stale or missing record (F5) is discarded and the next slot re-reads, then the control step
 * computes the SoC, the derating limits and the protection state and sends STATUS.
 */
#include <zephyr/kernel.h>
#include <zephyr/sys/printk.h>

#include "bms.h"
#include "chain.h"
#include "link.h"
#include "pdu.h"

#define TICK_MS 10u
#define LIMITS_PERIOD_MS 100u
#define MEASURE_FROM_MS 1000u
#define MEASURE_PERIOD_MS 100u

static struct bms bms;
static struct k_timer tick_timer;
static volatile bool limits_running;

/* The 10 ms tick (interrupt context: no sleeps, only uart_poll_out): LIMITS every 100 ms. */
static void tick(struct k_timer *timer)
{
    static uint32_t next_limits_ms;

    ARG_UNUSED(timer);
    if (!limits_running) {
        return;
    }
    uint32_t now = (uint32_t)k_uptime_get();

    if (next_limits_ms == 0u || (int32_t)(now - next_limits_ms) >= 0) {
        bms_limits_send(&bms);
        next_limits_ms = (next_limits_ms == 0u ? now : next_limits_ms) + LIMITS_PERIOD_MS;
        if ((int32_t)(now - next_limits_ms) >= 0) {
            next_limits_ms = now + LIMITS_PERIOD_MS;
        }
    }
}

int main(void)
{
    if (link_init() != 0) {
        printk("C NOLINK\n");
        return 0;
    }
    bms_init(&bms);
    printk("C READY\n");
    k_timer_init(&tick_timer, tick, NULL);
    k_timer_start(&tick_timer, K_MSEC(TICK_MS), K_MSEC(TICK_MS));
    limits_running = true;
    bms_startup(&bms);

    /* The measurement grid starts at 1.0 s; startup (addressing and PING) ends before that on
     * the bench, so the first slot is at exactly 1.0 s. */
    uint32_t next_ms = MEASURE_FROM_MS;
    uint32_t now = (uint32_t)k_uptime_get();
    uint32_t next_step_ms = now + TICK_MS;

    if ((int32_t)(now - next_ms) >= 0) {
        /* Startup overran 1.0 s: align on the absolute 100 ms grid. */
        next_ms = (now / MEASURE_PERIOD_MS + 1u) * MEASURE_PERIOD_MS;
    }
    while (true) {
        now = (uint32_t)k_uptime_get();
        if ((int32_t)(now - next_step_ms) >= 0) {
            bms_step(&bms, now);
            next_step_ms = now + TICK_MS;
        }
        if ((int32_t)(now - next_ms) >= 0) {
            bms_service(&bms, now);
            bms_slot(&bms, next_ms);
            next_ms += MEASURE_PERIOD_MS;
            while ((int32_t)((uint32_t)k_uptime_get() - next_ms) >= 0) {
                next_ms += MEASURE_PERIOD_MS;
            }
            continue;
        }
        {
            uint32_t wake = next_step_ms < next_ms ? next_step_ms : next_ms;
            uint32_t wait = wake > now ? wake - now : 1u;

            k_sleep(K_MSEC(wait > TICK_MS ? TICK_MS : wait));
        }
    }
    return 0;
}