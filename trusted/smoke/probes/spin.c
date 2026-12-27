/* Q2: a firmware that never sleeps. SPIN_YIELD=1 polls the link and yields, 0 is for(;;),
 * 2 waits for a flag in RAM that nothing sets, 3 is for(;;) with interrupts locked (what a fatal
 * halt does). */
#include <zephyr/device.h>
#include <zephyr/drivers/uart.h>
#include <zephyr/kernel.h>

#include "meter.h"

#ifndef SPIN_YIELD
#define SPIN_YIELD 1
#endif

void app_run(void)
{
	const struct device *link = DEVICE_DT_GET(DT_NODELABEL(usart2));
	uint8_t c;

	meter_start();
#if SPIN_YIELD == 3
	(void)irq_lock();
#endif
#if SPIN_YIELD == 2
	static volatile int flag;

	while (!flag) {
	}
#endif
	for (;;) {
#if SPIN_YIELD == 1
		uart_poll_in(link, &c);
		k_yield();
#else
		ARG_UNUSED(link);
		ARG_UNUSED(c);
#endif
	}
}
