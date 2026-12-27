/* UndaVerde harness (given; do not change): byte I/O on the RS-485 bus (USART3). */
#include <zephyr/device.h>
#include <zephyr/drivers/uart.h>
#include <zephyr/kernel.h>

#include "corridor.h"

void uv_rs485_init(void);

#define RING 256

static const struct device *const bus = DEVICE_DT_GET(DT_NODELABEL(usart3));
static struct {
	uint8_t b;
	int64_t t_ms;
} ring[RING];
static volatile uint32_t head, tail;

static void rx_isr(const struct device *dev, void *user_data)
{
	uint8_t b;

	ARG_UNUSED(user_data);
	while (uart_irq_update(dev) && uart_irq_rx_ready(dev) &&
	       uart_fifo_read(dev, &b, 1) == 1) {
		if (head - tail < RING) {
			ring[head % RING].b = b;
			ring[head % RING].t_ms = k_uptime_get();
			head = head + 1;
		}
	}
}

void uv_rs485_init(void)
{
	if (device_is_ready(bus)) {
		uart_irq_callback_user_data_set(bus, rx_isr, NULL);
		uart_irq_rx_enable(bus);
	}
}

int uv_bus_get(uint8_t *byte, int64_t *t_ms)
{
	if (tail == head) {
		return 0;
	}
	*byte = ring[tail % RING].b;
	*t_ms = ring[tail % RING].t_ms;
	tail = tail + 1;
	return 1;
}

void uv_bus_send(const uint8_t *buf, size_t len)
{
	for (size_t i = 0; i < len; i++) {
		uart_poll_out(bus, buf[i]);
	}
}
