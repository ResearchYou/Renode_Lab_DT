/* Given: the RS-485 side. The interrupt takes each byte with its time; rs485_send waits until the
 * last byte has left the line.
 */
#include <zephyr/kernel.h>
#include <zephyr/device.h>
#include <zephyr/drivers/uart.h>
#include <zephyr/init.h>

#include "gw_bus.h"

static const struct device *const bus = DEVICE_DT_GET(DT_NODELABEL(usart6));

struct rs485_byte {
	uint32_t t_us;
	uint8_t c;
};
K_MSGQ_DEFINE(rs485_rxq, sizeof(struct rs485_byte), 512, 4);

static void rs485_isr(const struct device *dev, void *user)
{
	ARG_UNUSED(user);
	while (uart_irq_update(dev) && uart_irq_rx_ready(dev)) {
		struct rs485_byte b;

		if (uart_fifo_read(dev, &b.c, 1) != 1) {
			break;
		}
		b.t_us = (uint32_t)k_cyc_to_us_floor64(k_cycle_get_64());
		(void)k_msgq_put(&rs485_rxq, &b, K_NO_WAIT);
	}
}

static int rs485_init(void)
{
	uart_irq_callback_user_data_set(bus, rs485_isr, NULL);
	uart_irq_rx_enable(bus);
	return 0;
}
SYS_INIT(rs485_init, APPLICATION, 0);

void rs485_send(const uint8_t *frame, size_t len)
{
	for (size_t i = 0; i < len; i++) {
		uart_poll_out(bus, frame[i]);
	}
	while (!uart_irq_tx_complete(bus)) {
		/* at most the time of the last byte */
	}
}

bool rs485_get(uint8_t *byte, uint32_t *t_us, k_timeout_t wait)
{
	struct rs485_byte b;

	if (k_msgq_get(&rs485_rxq, &b, wait) != 0) {
		return false;
	}
	*byte = b.c;
	*t_us = b.t_us;
	return true;
}

void rs485_flush(void)
{
	k_msgq_purge(&rs485_rxq);
}
