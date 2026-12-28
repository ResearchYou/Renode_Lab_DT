/* TurnKeeper harness: the UART with its receive interrupt, the clock, the registers of the bus
 * model (trusted/renode/BusPeer.cs). Do not change.
 */
#include <zephyr/kernel.h>
#include <zephyr/drivers/uart.h>
#include <zephyr/sys/sys_io.h>
#include <string.h>

#include <turnkeeper.h>

#define BUS		0x50000000u
#define REG_ADDRESS	(BUS + 0x000)
#define REG_SUCCESSOR	(BUS + 0x004)
#define REG_REPORT	(BUS + 0x008)
#define REG_REPORT_DATA	(BUS + 0x00c)
#define REG_POINT(p)	(BUS + 0x400 + 4u * (p))
#define READY		BIT(31)

static const struct device *const uart = DEVICE_DT_GET(DT_NODELABEL(usart2));
K_MSGQ_DEFINE(tk_rxq, sizeof(struct tk_byte), 512, 4);

static uint64_t cycles;
static uint32_t cycles_seen;

uint32_t tk_now_us(void)
{
	unsigned int key = irq_lock();
	uint32_t now = k_cycle_get_32();
	uint64_t us;

	cycles += (uint32_t)(now - cycles_seen);
	cycles_seen = now;
	us = k_cyc_to_us_floor64(cycles);
	irq_unlock(key);
	return (uint32_t)us;
}

/* the 32 bit cycle counter wraps every 25 s: look at it oftener than that */
static void keep_time(struct k_timer *t)
{
	ARG_UNUSED(t);
	(void)tk_now_us();
}
K_TIMER_DEFINE(tk_keep_time, keep_time, NULL);

static void isr(const struct device *dev, void *user)
{
	ARG_UNUSED(user);
	while (uart_irq_update(dev) && uart_irq_rx_ready(dev)) {
		struct tk_byte b = { .t_us = tk_now_us() };

		while (uart_fifo_read(dev, &b.byte, 1) == 1) {
			(void)k_msgq_put(&tk_rxq, &b, K_NO_WAIT);
		}
	}
}

void tk_io_init(void)
{
	uart_irq_callback_user_data_set(uart, isr, NULL);
	uart_irq_rx_enable(uart);
	k_timer_start(&tk_keep_time, K_SECONDS(1), K_SECONDS(1));
}

bool tk_bus_get(struct tk_byte *b, k_timeout_t wait)
{
	return k_msgq_get(&tk_rxq, b, wait) == 0;
}

void tk_bus_send(const uint8_t *p, size_t n)
{
	/* one frame is not cut by another thread's */
	unsigned int key = irq_lock();

	for (size_t i = 0; i < n; i++) {
		uart_poll_out(uart, p[i]);
	}
	irq_unlock(key);
}

uint8_t tk_address(void)
{
	return sys_read32(REG_ADDRESS);
}

uint8_t tk_successor(void)
{
	return sys_read32(REG_SUCCESSOR);
}

int16_t tk_point_read(uint8_t point)
{
	uint32_t v;

	sys_write32(1, REG_POINT(point));
	if (point >= TK_SLOW_POINT) {
		k_msleep(300);
	}
	/* the model keeps the read's time: it says when the value is there */
	while (((v = sys_read32(REG_POINT(point))) & READY) == 0) {
		k_usleep(500);
	}
	return (int16_t)(v & 0xffff);
}

bool tk_outbox_get(struct tk_msg *m)
{
	unsigned int key = irq_lock();
	uint32_t head = sys_read32(REG_REPORT);
	uint32_t data[2];

	if ((head & READY) != 0) {
		data[0] = sys_read32(REG_REPORT_DATA);
		data[1] = sys_read32(REG_REPORT_DATA + 4);
		m->dst = head & 0xff;
		m->len = (head >> 8) & 0xff;
		memcpy(m->data, data, sizeof(m->data));
	}
	irq_unlock(key);
	return (head & READY) != 0;
}
