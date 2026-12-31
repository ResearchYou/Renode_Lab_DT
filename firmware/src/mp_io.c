/* MedPanel harness: the pump registers of PanelPlant.cs, the input lines PC0..PC4, the
 * buzzer/lamp outputs PB5/PB6, the SPI1 display (PA4 chip select), the clock and the 500 us
 * tick sleep. Do not change.
 */
#include <zephyr/kernel.h>
#include <zephyr/device.h>
#include <zephyr/drivers/gpio.h>
#include <zephyr/drivers/spi.h>
#include <zephyr/sys/sys_io.h>
#include <string.h>

#include <medpanel.h>

#define MP_BASE		0x50000000u
#define PIN_IN(prop, i) GPIO_DT_SPEC_GET_BY_IDX(DT_PATH(zephyr_user), prop, i)

static const struct gpio_dt_spec inputs[5] = {
	PIN_IN(input_gpios, 0), PIN_IN(input_gpios, 1), PIN_IN(input_gpios, 2),
	PIN_IN(input_gpios, 3), PIN_IN(input_gpios, 4),
};
static const struct gpio_dt_spec bz = GPIO_DT_SPEC_GET(DT_PATH(zephyr_user), bz_gpios);
static const struct gpio_dt_spec lamp = GPIO_DT_SPEC_GET(DT_PATH(zephyr_user), lamp_gpios);
static const struct device *const spi = DEVICE_DT_GET(DT_NODELABEL(spi1));
static const struct spi_config spi_cfg = {
	.frequency = 1000000,
	.operation = SPI_OP_MODE_MASTER | SPI_WORD_SET(8) | SPI_TRANSFER_MSB,
	.slave = 0,
	.cs = SPI_CS_CONTROL_INIT(DT_NODELABEL(display)),
};

static uint64_t cycles;
static uint32_t cycles_seen;
static void (*input_fn)(void);
static struct gpio_callback input_cb;
static bool irq_ready;

uint32_t mp_now_us(void)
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
	(void)mp_now_us();
}
K_TIMER_DEFINE(mp_keep_time, keep_time, NULL);

void mp_io_init(void)
{
	for (int i = 0; i < 5; i++) {
		(void)gpio_pin_configure_dt(&inputs[i], GPIO_INPUT);
	}
	(void)gpio_pin_configure_dt(&bz, GPIO_OUTPUT_INACTIVE);
	(void)gpio_pin_configure_dt(&lamp, GPIO_OUTPUT_INACTIVE);
	if (!device_is_ready(spi)) {
		printk("MP no spi1\n");
	}
	k_timer_start(&mp_keep_time, K_SECONDS(1), K_SECONDS(1));
}

void mp_sleep_us(uint32_t us)
{
	if (us == 0) {
		us = 1;
	}
	k_usleep((int32_t)us);
}

void mp_pump_read(struct mp_pump *p)
{
	p->flow_mlh = (int16_t)(int32_t)sys_read32(MP_BASE + 0x00);
	p->reservoir_ml = (int16_t)(int32_t)sys_read32(MP_BASE + 0x04);
	p->pressure_mmhg = (int16_t)(int32_t)sys_read32(MP_BASE + 0x08);
	p->air_ul = (int16_t)(int32_t)sys_read32(MP_BASE + 0x0C);
	p->battery_pct = (int16_t)(int32_t)sys_read32(MP_BASE + 0x10);
}

uint8_t mp_input_read(void)
{
	gpio_port_value_t v = 0;

	(void)gpio_port_get_raw(inputs[0].port, &v);
	return (uint8_t)(v & 0x1Fu);
}

static void input_isr(const struct device *dev, struct gpio_callback *cb, uint32_t pins)
{
	ARG_UNUSED(dev);
	ARG_UNUSED(cb);
	ARG_UNUSED(pins);
	if (input_fn) {
		input_fn();
	}
}

void mp_on_input(void (*cb)(void))
{
	input_fn = cb;
	if (irq_ready) {
		return;
	}
	uint32_t mask = 0;

	for (int i = 0; i < 5; i++) {
		mask |= BIT(inputs[i].pin);
	}
	gpio_init_callback(&input_cb, input_isr, mask);
	(void)gpio_add_callback(inputs[0].port, &input_cb);
	for (int i = 0; i < 5; i++) {
		(void)gpio_pin_interrupt_configure_dt(&inputs[i], GPIO_INT_EDGE_BOTH);
	}
	irq_ready = true;
}

void mp_display_write(uint8_t row, uint8_t col, const char *text, uint8_t n)
{
	uint8_t buf[MP_COLUMNS + 3];
	uint8_t rx[MP_COLUMNS + 3];

	if (col >= MP_COLUMNS || n == 0) {
		return;
	}
	if ((uint16_t)col + n > MP_COLUMNS) {
		n = (uint8_t)(MP_COLUMNS - col);
	}
	buf[0] = row;
	buf[1] = col;
	buf[2] = n;
	memcpy(buf + 3, text, n);
	struct spi_buf tb = { .buf = buf, .len = (size_t)n + 3 };
	struct spi_buf rb = { .buf = rx, .len = (size_t)n + 3 };
	struct spi_buf_set txs = { .buffers = &tb, .count = 1 };
	struct spi_buf_set rxs = { .buffers = &rb, .count = 1 };

	(void)spi_transceive(spi, &spi_cfg, &txs, &rxs);
}

void mp_buzzer(int on)
{
	(void)gpio_pin_set_dt(&bz, on ? 1 : 0);
}

void mp_lamp(int on)
{
	(void)gpio_pin_set_dt(&lamp, on ? 1 : 0);
}