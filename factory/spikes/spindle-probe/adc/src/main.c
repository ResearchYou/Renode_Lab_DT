/* mt01 Q3: can Zephyr's ADC API read a converter model on this board, and what does a read cost
 * at a current loop's rate? LOOP: unset = ten reads, 1 = 5 kHz with no read, 2 = with a read of a
 * model's register, 3 = with adc_read.
 */
#include <zephyr/kernel.h>
#include <zephyr/drivers/adc.h>

#ifndef LOOP
#define LOOP 0
#endif

static const struct adc_dt_spec ch = ADC_DT_SPEC_GET(DT_PATH(zephyr_user));
static K_TIMER_DEFINE(tick, NULL, NULL);

int main(void)
{
	uint16_t sample = 0;
	struct adc_sequence seq = {.buffer = &sample, .buffer_size = sizeof(sample)};
	uint32_t sum = 0, loops = 0;

	printk("ADC ready=%d setup=%d\n", adc_is_ready_dt(&ch), adc_channel_setup_dt(&ch));
	adc_sequence_init_dt(&ch, &seq);
	if (LOOP) {
		k_timer_start(&tick, K_USEC(200), K_USEC(200));
		while (k_uptime_get_32() < 5000) {
			k_timer_status_sync(&tick);
			if (LOOP == 2) {
				sum += sys_read32(0x50000010);
			} else if (LOOP == 3) {
				adc_read_dt(&ch, &seq);
				sum += sample;
			}
			loops++;
		}
		printk("ADC LOOP=%d loops=%u sum=%u\n", LOOP, loops, sum);
		return 0;
	}
	for (int n = 0; n < 10; n++) {
		uint32_t t0 = k_cycle_get_32();
		int rc = adc_read_dt(&ch, &seq);

		printk("ADC t=%u rc=%d v=%u took_us=%u\n", k_uptime_get_32(), rc, sample,
		       k_cyc_to_us_floor32(k_cycle_get_32() - t0));
		k_msleep(10);
	}
	return 0;
}
