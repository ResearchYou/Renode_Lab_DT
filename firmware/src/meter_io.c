/* Harness-owned access code: the peer's registers, the pulse line (NVIC 62) and the
 * concentrator's link (USART2).
 *
 * The pulse line is a level line. The interrupt masks it before it calls back and
 * meter_pulses_take() unmasks it, so a callback may leave the read to a thread.
 */
#include <zephyr/device.h>
#include <zephyr/drivers/uart.h>
#include <zephyr/irq.h>
#include <zephyr/kernel.h>
#include <zephyr/sys/sys_io.h>

#include "meter.h"

#define PEER 0x50000000u
#define REG_PERIOD_MS (PEER + 0x00)
#define REG_START (PEER + 0x04)
#define REG_PULSES (PEER + 0x08)
#define REG_TEMP (PEER + 0x0c)
#define PULSE_IRQ 62
#define PULSE_IRQ_PRIO 2

static const struct device *const link = DEVICE_DT_GET(DT_NODELABEL(usart2));
static void (*pulse_cb)(void);
static void (*byte_cb)(uint8_t);

uint32_t meter_period_ticks(void)
{
	return sys_read32(REG_PERIOD_MS) * METER_TICKS_PER_MS;
}

int64_t meter_start(void)
{
	/* a sleep of one tick ends on a tick edge: START then lies on the tick */
	k_sleep(K_TICKS(1));
	sys_write32(1, REG_START);
	return k_uptime_ticks() + 2;
}

int16_t meter_temp_read(void)
{
	return (int16_t)sys_read32(REG_TEMP);
}

uint32_t meter_pulses_take(void)
{
	uint32_t n = sys_read32(REG_PULSES);

	irq_enable(PULSE_IRQ);
	return n;
}

static void pulse_isr(const void *arg)
{
	ARG_UNUSED(arg);
	irq_disable(PULSE_IRQ);
	if (pulse_cb != NULL) {
		pulse_cb();
	}
}

void meter_on_pulse(void (*cb)(void))
{
	pulse_cb = cb;
	IRQ_CONNECT(PULSE_IRQ, PULSE_IRQ_PRIO, pulse_isr, NULL, 0);
	irq_enable(PULSE_IRQ);
}

static void link_isr(const struct device *dev, void *user_data)
{
	uint8_t b;

	ARG_UNUSED(user_data);
	while (uart_irq_update(dev) && uart_irq_rx_ready(dev)) {
		if (uart_fifo_read(dev, &b, 1) == 1 && byte_cb != NULL) {
			byte_cb(b);
		}
	}
}

void meter_on_byte(void (*cb)(uint8_t byte))
{
	byte_cb = cb;
	uart_irq_callback_user_data_set(link, link_isr, NULL);
	uart_irq_rx_enable(link);
}

void meter_send(const uint8_t *frame, size_t len)
{
	for (size_t i = 0; i < len; i++) {
		uart_poll_out(link, frame[i]);
	}
}
