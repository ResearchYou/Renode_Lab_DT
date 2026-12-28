/* SteadyCut harness I/O layer: TIM1 CH1..3 (duty) and PD0..2 (enable) for the bridge,
 * PB5..7 Hall inputs, PB8 over-current input, the model's registers at 0x50000000 for the
 * currents and the command. Do not change.
 */
#include <zephyr/kernel.h>
#include <zephyr/drivers/gpio.h>
#include <zephyr/drivers/pwm.h>
#include "sc.h"

#define PLANT 0x50000000u
#define PERIOD 8400		/* TIM1 counts: 20 kHz at 168 MHz */
#define PIN_DT(prop, i) GPIO_DT_SPEC_GET_BY_IDX(DT_PATH(zephyr_user), prop, i)

static const struct device *const pwm = DEVICE_DT_GET(DT_NODELABEL(spindle_pwm));
static const struct gpio_dt_spec hall[3] = {
	PIN_DT(hall_gpios, 0), PIN_DT(hall_gpios, 1), PIN_DT(hall_gpios, 2),
};
static const struct gpio_dt_spec en[3] = {
	PIN_DT(en_gpios, 0), PIN_DT(en_gpios, 1), PIN_DT(en_gpios, 2),
};
static const struct gpio_dt_spec oc = PIN_DT(oc_gpios, 0);
static struct gpio_callback hall_cb, oc_cb;
static void (*hall_fn)(uint8_t code, uint32_t t_us);
static void (*oc_fn)(void);

uint32_t sc_time_us(void)
{
	return (uint32_t)k_cyc_to_us_floor64(k_cycle_get_64());
}

static void set_duty(int k, int duty)
{
	pwm_set_cycles(pwm, k + 1, PERIOD, (uint32_t)duty * PERIOD / SC_DUTY_MAX, PWM_POLARITY_NORMAL);
}

void sc_bridge(int hi, int lo, int duty)
{
	if (duty < 0 || duty > SC_DUTY_MAX) {
		return;		/* refused, the bridge unchanged */
	}
	if (hi < 0 || hi > 2 || lo < 0 || lo > 2 || hi == lo) {
		return;
	}
	unsigned int key = irq_lock();

	set_duty(lo, 0);
	set_duty(3 - hi - lo, 0);
	set_duty(hi, duty);
	gpio_port_set_masked_raw(en[0].port, 7, BIT(hi) | BIT(lo));
	irq_unlock(key);
}

void sc_bridge_off(void)
{
	gpio_port_set_masked_raw(en[0].port, 7, 0);
}

uint8_t sc_hall(void)
{
	gpio_port_value_t v;

	gpio_port_get_raw(hall[0].port, &v);
	return (v >> hall[0].pin) & 7;
}

static void hall_isr(const struct device *dev, struct gpio_callback *cb, uint32_t pins)
{
	ARG_UNUSED(dev);
	ARG_UNUSED(cb);
	ARG_UNUSED(pins);
	if (hall_fn) {
		hall_fn(sc_hall(), sc_time_us());
	}
}

static void oc_isr(const struct device *dev, struct gpio_callback *cb, uint32_t pins)
{
	ARG_UNUSED(dev);
	ARG_UNUSED(cb);
	ARG_UNUSED(pins);
	if (oc_fn) {
		oc_fn();
	}
}

void sc_on_hall(void (*cb)(uint8_t code, uint32_t t_us))
{
	hall_fn = cb;
	for (int k = 0; k < 3; k++) {
		gpio_pin_interrupt_configure_dt(&hall[k], GPIO_INT_EDGE_BOTH);
	}
}

void sc_on_overcurrent(void (*cb)(void))
{
	oc_fn = cb;
	gpio_pin_interrupt_configure_dt(&oc, GPIO_INT_EDGE_TO_ACTIVE);
}

bool sc_overcurrent(void)
{
	return gpio_pin_get_raw(oc.port, oc.pin) > 0;
}

void sc_currents(int32_t ma[3])
{
	for (int k = 0; k < 3; k++) {
		ma[k] = (int32_t)sys_read32(PLANT + 0x10 + 4 * k);
	}
}

void sc_command(struct sc_cmd *c)
{
	c->number = sys_read32(PLANT + 0x04);
	c->rpm = (int32_t)sys_read32(PLANT + 0x08);
}

void sc_init(void)
{
	for (int k = 0; k < 3; k++) {
		gpio_pin_configure_dt(&en[k], GPIO_OUTPUT_INACTIVE);
		gpio_pin_configure_dt(&hall[k], GPIO_INPUT);
		set_duty(k, 0);
	}
	gpio_pin_configure_dt(&oc, GPIO_INPUT);
	gpio_init_callback(&hall_cb, hall_isr,
			   BIT(hall[0].pin) | BIT(hall[1].pin) | BIT(hall[2].pin));
	gpio_add_callback(hall[0].port, &hall_cb);
	gpio_init_callback(&oc_cb, oc_isr, BIT(oc.pin));
	gpio_add_callback(oc.port, &oc_cb);
}