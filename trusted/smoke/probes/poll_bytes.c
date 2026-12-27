/* Q4: the link polled with uart_poll_in, one byte a round, k_msleep(1) between rounds. Each
 * byte is MARK 0x100 + byte, each error flag set MARK 0x200 + flags. */
#include <zephyr/device.h>
#include <zephyr/drivers/uart.h>
#include <zephyr/kernel.h>

#include "meter.h"
#include "smoke.h"

void app_run(void)
{
	const struct device *link = DEVICE_DT_GET(DT_NODELABEL(usart2));
	uint8_t c;

	meter_start();
	for (;;) {
		if (uart_poll_in(link, &c) == 0) {
			mark(0x100 + c);
		}
		int err = uart_err_check(link);

		if (err > 0) {
			mark(0x200 + err);
		}
		k_msleep(1);
	}
}
