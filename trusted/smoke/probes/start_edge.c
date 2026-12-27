/* Q2: how long after a tick edge does the given meter_start() write START? A k_timer of one
 * tick marks every edge from its handler (in the tick interrupt); meter_start() is then called
 * from many phases of a tick. START minus the MARK before it is the answer. */
#include <zephyr/kernel.h>
#include <zephyr/sys/sys_io.h>

#include "meter.h"

#define REG_MARK 0x50000010u

static void on_tick(struct k_timer *t)
{
	sys_write32(1, REG_MARK);
}
static K_TIMER_DEFINE(tick_timer, on_tick, NULL);

void app_run(void)
{
	k_timer_start(&tick_timer, K_TICKS(1), K_TICKS(1));
	for (int i = 0; i < 80; i++) {
		k_msleep(10);
		k_busy_wait((i * 37) % 500);
		(void)meter_start();
	}
	k_timer_stop(&tick_timer);
	for (;;) {
		k_sleep(K_FOREVER);
	}
}
