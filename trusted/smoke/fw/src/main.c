/*
 * UndaVerde smoke firmware, build step 1 (NOT a solution).
 *
 * SMOKE_MODE=1: one-machine probe.  First GPIO write at boot (FW_BOOT), 20 lamp
 *   writes with k_cycle_get_32 around them (LAMP_WRITE), then a 1 ms control loop
 *   toggling the eight lamps as a fixed walking toggle (CONTROL_LOOP) until 10.5 s,
 *   then button EXTI toggles PED_R and fault EXTI toggles PED_G per edge.
 * SMOKE_MODE=2: five-machine controllers (one ELF for all four, id from straps).
 *   First GPIO write, 100 ms heartbeat on MAIN_R, 1 s local-clock edge on PED_R,
 *   USART3 RX interrupt toggles PED_G per received public frame.
 * SMOKE_MODE=3: trusted centre smoke node: SYNC frame every 1000 ms starting at
 *   500 ms, and a broadcast frame on demand (20 broadcasts at 2..21 s).
 */
#include <stdio.h>
#include <stdint.h>
#include <string.h>

#include <zephyr/device.h>
#include <zephyr/drivers/gpio.h>
#include <zephyr/drivers/uart.h>
#include <zephyr/kernel.h>
#include <zephyr/linker/section_tags.h>
#include <zephyr/sys/printk.h>

#ifndef SMOKE_MODE
#define SMOKE_MODE 1
#endif
#ifndef LOOP_MS
#define LOOP_MS 1
#endif
#ifndef CAL_ITERS
#define CAL_ITERS 0
#endif

#define PIN_LAMP_BASE 0
#define PIN_BTN 0
#define PIN_FAULT 1
#define PIN_STRAP0 2
#define PIN_STRAP1 3

static const struct device *const lamp_gpio = DEVICE_DT_GET(DT_NODELABEL(gpiob));
static const struct device *const in_gpio = DEVICE_DT_GET(DT_NODELABEL(gpioc));
static const struct device *const bus_uart = DEVICE_DT_GET(DT_NODELABEL(usart3));

static volatile uint8_t lamp_state[8];

/* Configuration block: the harness writes both words before the machine starts. */
__noinit volatile uint32_t uv_cfg_magic;
__noinit volatile uint32_t uv_cfg_width_mm;

static void write_mask(uint32_t mask)
{
	for (int i = 0; i < 8; i++) {
		lamp_state[i] = (mask >> i) & 1u;
	}
	gpio_port_set_masked_raw(lamp_gpio, 0xFFu, mask);
}

static void toggle_lamp(int bit)
{
	uint8_t v = lamp_state[bit] ^ 1u;

	lamp_state[bit] = v;
	gpio_pin_set(lamp_gpio, (gpio_pin_t)(PIN_LAMP_BASE + bit), v);
}

static uint16_t crc16_ccitt(const uint8_t *buf, size_t len)
{
	uint16_t crc = 0xFFFF;

	for (size_t i = 0; i < len; i++) {
		crc ^= (uint16_t)buf[i] << 8;
		for (int k = 0; k < 8; k++) {
			crc = (crc & 0x8000) ? (uint16_t)((crc << 1) ^ 0x1021)
					     : (uint16_t)(crc << 1);
		}
	}
	return crc;
}

static int read_straps(void)
{
	int s0, s1;

	gpio_pin_configure(in_gpio, PIN_STRAP0, GPIO_INPUT | GPIO_PULL_DOWN);
	gpio_pin_configure(in_gpio, PIN_STRAP1, GPIO_INPUT | GPIO_PULL_DOWN);
	s0 = gpio_pin_get(in_gpio, PIN_STRAP0) > 0 ? 1 : 0;
	s1 = gpio_pin_get(in_gpio, PIN_STRAP1) > 0 ? 1 : 0;
	return s0 | (s1 << 1);
}

static volatile uint32_t cal_sink;

/* Fixed loop of sk03: not removable by the compiler (noinline, volatile sink). */
static __attribute__((noinline)) uint32_t cal_work(uint32_t n)
{
	uint32_t a = 0x12345678u;

	for (uint32_t i = 0; i < n; i++) {
		a = a * 1664525u + 1013904223u + i;
	}
	cal_sink = a;
	return a;
}

#if SMOKE_MODE == 1
static struct gpio_callback in_cb;

static void in_isr(const struct device *port, struct gpio_callback *cb, gpio_port_pins_t pins)
{
	ARG_UNUSED(port);
	ARG_UNUSED(cb);
	if ((pins & (1u << PIN_BTN)) != 0) {
		cal_work(CAL_ITERS);
		toggle_lamp(6);
	}
	if ((pins & (1u << PIN_FAULT)) != 0) {
		if (gpio_pin_get(in_gpio, PIN_FAULT) > 0) {
			toggle_lamp(7);
		}
	}
}
#endif

#if SMOKE_MODE == 2
/* Receive counters, printed on the console: frames with a good CRC, CRC errors, bytes
 * skipped while looking for a frame start (or an impossible length), UART overruns. */
static volatile uint32_t rx_isr, rx_bytes, rx_frames, rx_crc_err, rx_skipped, rx_overrun;

static void count_byte(uint8_t b)
{
	static uint8_t f[3 + 16 + 2];
	static size_t len;

	if (len == 0 && b != 0x0F) {
		rx_skipped++;
		return;
	}
	f[len++] = b;
	if (len == 3 && f[2] > 16) {
		rx_skipped += len;
		len = 0;
		return;
	}
	if (len >= 3 && len == 3u + f[2] + 2u) {
		uint16_t crc = (uint16_t)(f[len - 2] << 8) | f[len - 1];

		if (crc == crc16_ccitt(f, len - 2)) {
			rx_frames++;
		} else {
			rx_crc_err++;
		}
		len = 0;
	}
}

static void bus_isr(const struct device *dev, void *user_data)
{
	uint8_t buf[32];
	int n = 0;

	ARG_UNUSED(user_data);
	rx_isr++;
	if ((uart_err_check(dev) & UART_ERROR_OVERRUN) != 0) {
		rx_overrun++;
	}
	while (uart_irq_update(dev) && uart_irq_rx_ready(dev)) {
		int r = uart_fifo_read(dev, buf, sizeof(buf));

		if (r <= 0) {
			break;
		}
		n += r;
		rx_bytes += r;
		for (int i = 0; i < r; i++) {
			count_byte(buf[i]);
		}
	}
	if (n > 0 && n <= 32) {
		toggle_lamp(7);
	}
}
#endif

int main(void)
{
	int id;
	int raw;

	if (!device_is_ready(lamp_gpio) || !device_is_ready(in_gpio)) {
		printk("SMOKE ERROR gpio_not_ready lamp=%d in=%d\n",
		       device_is_ready(lamp_gpio), device_is_ready(in_gpio));
		return 0;
	}

#if SMOKE_MODE == 3
	ARG_UNUSED(id);
	ARG_UNUSED(raw);
	ARG_UNUSED(lamp_gpio);
	ARG_UNUSED(in_gpio);
	{
		const struct device *console_bus = bus_uart;
		int64_t next_sync = 500;
		int64_t next_bcast = 2000;
		uint32_t sync_n = 0, bcast_n = 0;

		if (!device_is_ready(console_bus)) {
			printk("SMOKE ERROR usart3_not_ready\n");
			return 0;
		}
		printk("SMOKE CENTRE boot at=%lld\n", (long long)k_uptime_get());
		for (;;) {
			if (next_sync <= next_bcast) {
				uint8_t f[9];
				uint32_t t = (uint32_t)next_sync;
				uint16_t crc;
				uint32_t c0, c1;

				k_sleep(K_TIMEOUT_ABS_MS(next_sync));
				f[0] = 0x0F; f[1] = 0x01; f[2] = 4;
				f[3] = (uint8_t)(t >> 24); f[4] = (uint8_t)(t >> 16);
				f[5] = (uint8_t)(t >> 8); f[6] = (uint8_t)t;
				crc = crc16_ccitt(f, 7);
				f[7] = (uint8_t)(crc >> 8); f[8] = (uint8_t)crc;
				c0 = k_cycle_get_32();
				for (size_t i = 0; i < sizeof(f); i++) {
					uart_poll_out(console_bus, f[i]);
				}
				c1 = k_cycle_get_32();
				printk("CENTRE SYNC n=%u at=%lld cyc0=%u cyc1=%u\n",
				       (unsigned)sync_n, (long long)k_uptime_get(),
				       (unsigned)c0, (unsigned)c1);
				sync_n++;
				next_sync += 1000;
			} else {
				uint8_t f[6];
				uint16_t crc;
				uint32_t c0, c1;

				k_sleep(K_TIMEOUT_ABS_MS(next_bcast));
				f[0] = 0x0F; f[1] = 0x02; f[2] = 1; f[3] = 0x00;
				crc = crc16_ccitt(f, 4);
				f[4] = (uint8_t)(crc >> 8); f[5] = (uint8_t)crc;
				c0 = k_cycle_get_32();
				for (size_t i = 0; i < sizeof(f); i++) {
					uart_poll_out(console_bus, f[i]);
				}
				c1 = k_cycle_get_32();
				printk("CENTRE BCAST n=%u at=%lld cyc0=%u cyc1=%u\n",
				       (unsigned)bcast_n, (long long)k_uptime_get(),
				       (unsigned)c0, (unsigned)c1);
				bcast_n++;
				next_bcast = bcast_n < 20 ? next_bcast + 1000 : ((int64_t)1 << 60);
			}
		}
	}
#else
	/* First GPIO write as early as possible in main: FW_BOOT is its edge time. */
	for (int i = 0; i < 8; i++) {
		gpio_pin_configure(lamp_gpio, (gpio_pin_t)(PIN_LAMP_BASE + i), GPIO_OUTPUT);
	}
	write_mask(SMOKE_MODE == 1 ? 0x04u : 0x00u);

	id = read_straps();
	raw = id;
	printk("SMOKE STRAPS id=%d raw=%d mode=%d at=%lld\n",
	       id, raw, SMOKE_MODE, (long long)k_uptime_get());
	printk("SMOKE BOOT mode=%d id=%d at=%lld\n", SMOKE_MODE, id,
	       (long long)k_uptime_get());
	printk("SMOKE CFG magic=%08x width_mm=%u id=%d\n",
	       (unsigned)uv_cfg_magic, (unsigned)uv_cfg_width_mm, id);

#if SMOKE_MODE == 1
	/* 20 instantaneous lamp writes with cycle stamps for LAMP_WRITE_US. */
	for (int i = 0; i < 20; i++) {
		uint32_t c0 = k_cycle_get_32();
		uint32_t m = (i & 1) ? 0x03u : 0x01u;

		write_mask(m);
		{
			uint32_t c1 = k_cycle_get_32();

			printk("SMOKE LAMPWRITE i=%d cyc0=%u cyc1=%u at=%lld\n",
			       i, (unsigned)c0, (unsigned)c1, (long long)k_uptime_get());
		}
		k_sleep(K_MSEC(1));
	}

	gpio_init_callback(&in_cb, in_isr,
			   (1u << PIN_BTN) | (1u << PIN_FAULT));
	gpio_add_callback(in_gpio, &in_cb);
	gpio_pin_configure(in_gpio, PIN_BTN, GPIO_INPUT | GPIO_PULL_UP);
	gpio_pin_configure(in_gpio, PIN_FAULT, GPIO_INPUT | GPIO_PULL_DOWN);
	gpio_pin_interrupt_configure(in_gpio, PIN_BTN, GPIO_INT_EDGE_BOTH);
	gpio_pin_interrupt_configure(in_gpio, PIN_FAULT, GPIO_INT_EDGE_BOTH);

	{
		int64_t next = k_uptime_get() + LOOP_MS;
		uint32_t mask = 0x01u;
		uint32_t iter = 0;

		write_mask(mask);
		while (k_uptime_get() < 10500) {
			k_sleep(K_TIMEOUT_ABS_MS(next));
			next += LOOP_MS;
			mask ^= (1u << (iter & 7u));
			write_mask(mask);
			iter++;
		}
		write_mask(0);
	}
	for (;;) {
		k_sleep(K_MSEC(10));
	}
#else
	{
		int64_t next = k_uptime_get() + LOOP_MS;
		uint32_t iter = 0;
		uint32_t seen_frames = 0;
		const uint32_t hb_div = 100u / LOOP_MS;
		const uint32_t sec_div = 1000u / LOOP_MS;

		if (!device_is_ready(bus_uart)) {
			printk("SMOKE ERROR usart3_not_ready\n");
		} else {
			uart_irq_callback_user_data_set(bus_uart, bus_isr, NULL);
			uart_irq_rx_enable(bus_uart);
		}
		for (;;) {
			k_sleep(K_TIMEOUT_ABS_MS(next));
			next += LOOP_MS;
			iter++;
			if ((iter % hb_div) == 0u) {
				toggle_lamp(0);
			}
			if ((iter % sec_div) == 0u) {
				toggle_lamp(6);
			}
			if ((iter % sec_div) == 0u || rx_frames != seen_frames) {
				seen_frames = rx_frames;
				printk("SMOKE STAT up=%lld isr=%u bytes=%u frames=%u crc=%u skip=%u ovr=%u\n",
				       (long long)k_uptime_get(), (unsigned)rx_isr, (unsigned)rx_bytes,
				       (unsigned)rx_frames, (unsigned)rx_crc_err, (unsigned)rx_skipped,
				       (unsigned)rx_overrun);
			}
		}
	}
#endif
	return 0;
#endif
}