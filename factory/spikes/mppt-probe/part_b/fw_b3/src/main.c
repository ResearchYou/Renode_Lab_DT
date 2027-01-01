/* B3 firmware: reference P&O (step 10/1000, 30 ms period, 15 ms settle, average 8)
 * with Zephyr's real ADC and PWM drivers on stm32f4_disco. Called every 1 ms. */
#include <zephyr/kernel.h>
#include <zephyr/device.h>
#include <zephyr/drivers/adc.h>
#include <zephyr/drivers/pwm.h>

#define STEP 10
#define PERIOD 30
#define SETTLE 15
#define AVGN 8
#define N_TICKS 60000

static const struct adc_dt_spec ch1 = ADC_DT_SPEC_GET_BY_IDX(DT_PATH(zephyr_user), 0);
static const struct adc_dt_spec ch2 = ADC_DT_SPEC_GET_BY_IDX(DT_PATH(zephyr_user), 1);
static const struct adc_dt_spec ch3 = ADC_DT_SPEC_GET_BY_IDX(DT_PATH(zephyr_user), 2);
static const struct device *pwm_dev = DEVICE_DT_GET(DT_NODELABEL(pwm4));
static K_TIMER_DEFINE(tick, NULL, NULL);

static uint16_t raw[3];
static struct adc_sequence seq = { .buffer = raw, .buffer_size = sizeof(raw) };

static int clampd(int x) { return x < 0 ? 0 : (x > 950 ? 950 : x); }

int main(void)
{
    int duty = 500, dir = 1, have_prev = 0, nsum = 0;
    double sum_v = 0, sum_i = 0, sum_p = 0;
    double p_last = 0, prev_p = -1.0;
    uint32_t fail = 0;

    printk("FW start adc=%d%d%d pwm=%d\n", adc_is_ready_dt(&ch1), adc_is_ready_dt(&ch2),
           adc_is_ready_dt(&ch3), device_is_ready(pwm_dev));
    adc_channel_setup_dt(&ch1); adc_channel_setup_dt(&ch2); adc_channel_setup_dt(&ch3);
    adc_sequence_init_dt(&ch1, &seq);
    seq.channels = BIT(ch1.channel_id) | BIT(ch2.channel_id) | BIT(ch3.channel_id);
    seq.buffer_size = sizeof(raw);
    pwm_set_cycles(pwm_dev, 1, 1000, duty, 0);
    k_timer_start(&tick, K_MSEC(1), K_MSEC(1));
    for (int k = 0; k < N_TICKS; k++) {
        k_timer_status_sync(&tick);
        int cyc = k % PERIOD;
        if (cyc == 0) {
            if (have_prev) {
                if (!(p_last > prev_p)) dir = -dir;
                int nd = duty + dir * STEP;
                if (nd < 0 || nd > 950) {
                    dir = -dir;
                    nd = clampd(duty + dir * STEP);
                }
                duty = nd;
                prev_p = p_last;
            } else {
                prev_p = -1.0;
            }
            pwm_set_cycles(pwm_dev, 1, 1000, duty, 0);
            sum_v = sum_i = sum_p = 0; nsum = 0;
        }
        if (cyc >= SETTLE && cyc < SETTLE + AVGN && nsum < AVGN) {
            if (adc_read(ch1.dev, &seq)) { fail++; continue; }
            double vp = raw[0] * (40.0 / 4095.0);
            double ip = raw[1] * (2.0 / 4095.0);
#ifdef B3_DBG
            if (k < 90) printk("DBG k=%d raw=%u,%u,%u duty=%d\n", k, raw[0], raw[1], raw[2], duty);
#endif
            sum_v += vp; sum_i += ip; sum_p += vp * ip; nsum++;
        }
        if (cyc == PERIOD - 1) {
            if (nsum > 0) { p_last = sum_p / nsum; }
            have_prev = 1;
        }
    }
    printk("FW END k=%d duty=%d fail=%u\n", N_TICKS, duty, fail);
    return 0;
}
