/* MeterLink harness: the UART with its receive interrupt, the clock, the registers of the
 * reader model (trusted/renode/ReaderPeer.cs). Do not change.
 */
#include <zephyr/kernel.h>
#include <zephyr/drivers/uart.h>
#include <zephyr/sys/sys_io.h>
#include <string.h>

#include <meterlink.h>

#define ML_BASE		0x50000000u
#define REG_ADDRESS	(ML_BASE + 0x000)
#define REG_REQUEST	(ML_BASE + 0x004)
#define REG_LENGTH	(ML_BASE + 0x008)
#define REG_DATA	(ML_BASE + 0x100)
#define READY		BIT(31)

static const struct device *const uart = DEVICE_DT_GET(DT_NODELABEL(usart2));
K_MSGQ_DEFINE(ml_rxq, sizeof(uint8_t), 512, 4);

static uint64_t cycles;
static uint32_t cycles_seen;

uint32_t ml_now_us(void)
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
	(void)ml_now_us();
}
K_TIMER_DEFINE(ml_keep_time, keep_time, NULL);

static void isr(const struct device *dev, void *user)
{
	ARG_UNUSED(user);
	while (uart_irq_update(dev) && uart_irq_rx_ready(dev)) {
		uint8_t b;

		while (uart_fifo_read(dev, &b, 1) == 1) {
			(void)k_msgq_put(&ml_rxq, &b, K_NO_WAIT);
		}
	}
}

void ml_io_init(void)
{
	uart_irq_callback_user_data_set(uart, isr, NULL);
	uart_irq_rx_enable(uart);
	k_timer_start(&ml_keep_time, K_SECONDS(1), K_SECONDS(1));
}

bool ml_byte_get(uint8_t *b, uint32_t wait_us)
{
	if (wait_us == 0) {
		return k_msgq_get(&ml_rxq, b, K_NO_WAIT) == 0;
	}
	return k_msgq_get(&ml_rxq, b, K_USEC(wait_us)) == 0;
}

void ml_send(const uint8_t *p, size_t n)
{
	/* one frame is not cut by another thread's */
	unsigned int key = irq_lock();

	for (size_t i = 0; i < n; i++) {
		uart_poll_out(uart, p[i]);
	}
	irq_unlock(key);
}

uint8_t ml_address(void)
{
	return (uint8_t)sys_read32(REG_ADDRESS);
}

size_t ml_reg_read(uint16_t reg, uint8_t *out, size_t max)
{
	uint32_t v, len;

	sys_write32(reg, REG_REQUEST);
	v = sys_read32(REG_LENGTH);
	if ((v & READY) == 0) {
		return 0;
	}
	len = v & 0xffff;
	if (len > max) {
		len = max;
	}
	for (size_t i = 0; i < len; i += 4) {
		uint32_t w = sys_read32(REG_DATA + i);
		size_t n = len - i < 4 ? len - i : 4;

		memcpy(out + i, &w, n);
	}
	return len;
}