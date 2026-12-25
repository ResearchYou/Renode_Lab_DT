/* Probe RTU device: its address is a word the runner writes into flash. It answers a 12 byte request
 * addressed to it after 5 ms and notes the gaps inside the request and the silence before it.
 */
#include <zephyr/kernel.h>
#include <zephyr/device.h>
#include <zephyr/drivers/uart.h>
#include <zephyr/sys/printk.h>

#define FRAME 12

static const struct device *const bus = DEVICE_DT_GET(DT_NODELABEL(usart3));
struct rx { uint32_t t_us; uint8_t c; };
K_MSGQ_DEFINE(rxq, sizeof(struct rx), 256, 4);

static void bus_isr(const struct device *dev, void *user)
{
	ARG_UNUSED(user);
	while (uart_irq_update(dev) && uart_irq_rx_ready(dev)) {
		struct rx b;

		if (uart_fifo_read(dev, &b.c, 1) != 1) {
			break;
		}
		b.t_us = (uint32_t)k_cyc_to_us_floor64(k_cycle_get_64());
		(void)k_msgq_put(&rxq, &b, K_NO_WAIT);
	}
}

int main(void)
{
	uint8_t me = *(volatile uint32_t *)0x080FC000;
	uint8_t f[FRAME];
	uint32_t n = 0, mine = 0, other = 0, resync = 0, last = 0, gap = 0, before = 0;
	struct rx b;

	uart_irq_callback_user_data_set(bus, bus_isr, NULL);
	uart_irq_rx_enable(bus);
	printk("D%u BOOT\n", me);
	for (;;) {
		k_msgq_get(&rxq, &b, K_FOREVER);
		if (n > 0 && b.t_us - last > 3000) {
			resync++;
			printk("D%u resync dropped=%u gap_us=%u t_us=%u\n", me, n, b.t_us - last, b.t_us);
			n = 0;
		}
		if (n == 0) {
			before = b.t_us - last;
			gap = 0;
		} else if (b.t_us - last > gap) {
			gap = b.t_us - last;
		}
		last = b.t_us;
		f[n++] = b.c;
		if (n < FRAME) {
			continue;
		}
		n = 0;
		if (f[0] != me || f[10] != 0x5A || f[11] != 0xA5) {
			other++;
			continue;
		}
		mine++;
		printk("D%u req n=%u cid=%u seq=%u t_us=%u gap_in_frame_us=%u silence_before_us=%u other=%u resync=%u\n",
		       me, mine, f[1], f[5], b.t_us, gap, before, other, resync);
		k_usleep(5000);
		for (int k = 6; k <= 9; k++) {
			f[k] = (uint8_t)(~f[k] ^ (me * 0x11));
		}
		f[10] = 0xC3;
		f[11] = 0x3C;
		for (int i = 0; i < FRAME; i++) {
			uart_poll_out(bus, f[i]);
		}
	}
	return 0;
}
