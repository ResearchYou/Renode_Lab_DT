/* Cost probes: a node that never sleeps. SPIN_YIELD: a k_yield loop on tk_bus_get(K_NO_WAIT);
 * otherwise a loop that reads the receive register.
 */
#include <zephyr/drivers/uart.h>

#include <turnkeeper.h>

void tk_run(void)
{
	const struct device *uart = DEVICE_DT_GET(DT_NODELABEL(usart2));

	for (;;) {
#ifdef SPIN_YIELD
		struct tk_byte b;

		if (!tk_bus_get(&b, K_NO_WAIT)) {
			k_yield();
		}
		ARG_UNUSED(uart);
#else
		unsigned char c;

		(void)uart_poll_in(uart, &c);
#endif
	}
}
