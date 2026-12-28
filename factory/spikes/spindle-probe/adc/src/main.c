/* mt01 Q3: can Zephyr's ADC API read a converter model on this board? */
#include <zephyr/kernel.h>
#include <zephyr/drivers/adc.h>

static const struct adc_dt_spec ch = ADC_DT_SPEC_GET(DT_PATH(zephyr_user));

int main(void)
{
	uint16_t sample = 0;
	struct adc_sequence seq = {.buffer = &sample, .buffer_size = sizeof(sample)};

	printk("ADC ready=%d setup=%d\n", adc_is_ready_dt(&ch), adc_channel_setup_dt(&ch));
	adc_sequence_init_dt(&ch, &seq);
	for (int n = 0; n < 10; n++) {
		uint32_t t0 = k_cycle_get_32();
		int rc = adc_read_dt(&ch, &seq);

		printk("ADC t=%u rc=%d v=%u took_us=%u\n", k_uptime_get_32(), rc, sample,
		       k_cyc_to_us_floor32(k_cycle_get_32() - t0));
		k_msleep(10);
	}
	return 0;
}
