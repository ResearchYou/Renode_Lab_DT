/* N machines on one UART hub. Each sends 8 bytes every 5 ms, works in between, and logs what it hears. */
#include <zephyr/kernel.h>
#include <zephyr/drivers/uart.h>
#include <zephyr/sys/crc.h>
#include <zephyr/sys/printk.h>

#define ID (*(const volatile uint32_t *)0x080FC000)
static const struct device *const bus = DEVICE_DT_GET(DT_NODELABEL(usart3));
static struct { uint32_t us; uint8_t b; } first[12];
static uint32_t n, crc_data, crc_time;

static void isr(const struct device *d, void *u)
{
	uint8_t b;

	while (uart_irq_update(d) && uart_irq_rx_ready(d) && uart_fifo_read(d, &b, 1) == 1) {
		uint32_t us = (uint32_t)k_cyc_to_us_floor64(k_cycle_get_32());

		if (n < ARRAY_SIZE(first)) {
			first[n].us = us;
			first[n].b = b;
		}
		n++;
		crc_data = crc32_ieee_update(crc_data, &b, 1);
		crc_time = crc32_ieee_update(crc_time, (uint8_t *)&us, 4);
	}
}

int main(void)
{
	uint32_t id = ID, work = 0;

	uart_irq_callback_user_data_set(bus, isr, NULL);
	uart_irq_rx_enable(bus);
	for (uint32_t k = 0; k < 400; k++) {
		k_sleep(K_TIMEOUT_ABS_US(50000 + id * 170 + k * 5000));
		for (int i = 0; i < 8; i++) {
			uart_poll_out(bus, (uint8_t)(id << 4 | (k + i) & 15));
		}
		for (volatile uint32_t i = 0; i < 20000 + 1000 * id; i++) {
			work += i;
		}
	}
	k_sleep(K_TIMEOUT_ABS_MS(2200));
	for (uint32_t i = 0; i < MIN(n, ARRAY_SIZE(first)); i++) {
		printk("RX %u %02x\n", first[i].us, first[i].b);
	}
	printk("END n%u rx=%u data=%08x time=%08x\n", id, n, crc_data, crc_time);
	return 0;
}
