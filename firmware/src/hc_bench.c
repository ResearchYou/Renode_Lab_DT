/* HelioCharge harness: ADC1 channels 1..3 (panel voltage, panel current, battery voltage),
 * TIM4 CH1 PWM (ARR 999, duty in thousandths), the enable output PE0 and the status
 * register at 0x50000000. */
#include <zephyr/kernel.h>
#include <zephyr/device.h>
#include <zephyr/drivers/adc.h>
#include <zephyr/drivers/gpio.h>
#include <zephyr/drivers/pwm.h>
#include <zephyr/sys/printk.h>
#include <zephyr/sys/sys_io.h>

#include "hc.h"

#define PLANT 0x50000000u

static const struct adc_dt_spec ch1 = ADC_DT_SPEC_GET_BY_IDX(DT_PATH(zephyr_user), 0);
static const struct adc_dt_spec ch2 = ADC_DT_SPEC_GET_BY_IDX(DT_PATH(zephyr_user), 1);
static const struct adc_dt_spec ch3 = ADC_DT_SPEC_GET_BY_IDX(DT_PATH(zephyr_user), 2);
static const struct gpio_dt_spec enable = GPIO_DT_SPEC_GET(DT_PATH(zephyr_user), enable_gpios);
static const struct device *pwm_dev = DEVICE_DT_GET(DT_NODELABEL(pwm4));
static struct adc_sequence seq;
static uint16_t raw[3];

void hc_bench_init(void)
{
	int rc;

	printk("HC_BOOT adc=%d%d%d pwm=%d gpio=%d\n",
	       adc_is_ready_dt(&ch1), adc_is_ready_dt(&ch2), adc_is_ready_dt(&ch3),
	       device_is_ready(pwm_dev), gpio_is_ready_dt(&enable));
	adc_channel_setup_dt(&ch1);
	adc_channel_setup_dt(&ch2);
	adc_channel_setup_dt(&ch3);
	adc_sequence_init_dt(&ch1, &seq);
	seq.channels = BIT(ch1.channel_id) | BIT(ch2.channel_id) | BIT(ch3.channel_id);
	seq.buffer = raw;
	seq.buffer_size = sizeof(raw);
	rc = gpio_pin_configure_dt(&enable, GPIO_OUTPUT_INACTIVE);
	printk("HC_PINS gpio_rc=%d pwm_rc=%d\n", rc, pwm_set_cycles(pwm_dev, 1, 1000, 0, 0));
	hc_set_status(0);
}

uint64_t hc_now_us(void)
{
	return k_ticks_to_us_floor64((uint64_t)k_uptime_ticks());
}

void hc_read_raw(int *vp, int *ip, int *vb)
{
	if (adc_read(ch1.dev, &seq) != 0) {
		*vp = *ip = *vb = 0;
		return;
	}
	*vp = raw[0];
	*ip = raw[1];
	*vb = raw[2];
}

void hc_set_duty(int permille)
{
	if (permille < 0)
		permille = 0;
	if (permille > HC_DUTY_MAX)
		permille = HC_DUTY_MAX;
	pwm_set_cycles(pwm_dev, 1, 1000, permille, 0);
}

void hc_set_enable(int on)
{
	gpio_pin_set_dt(&enable, on ? 1 : 0);
}

void hc_set_status(uint32_t status)
{
	sys_write32(status, PLANT);
}
