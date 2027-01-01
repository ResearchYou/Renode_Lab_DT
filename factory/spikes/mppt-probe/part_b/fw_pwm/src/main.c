/* B2 probe firmware: PWM output on TIM4 CH1 through pwm_set_cycles. */
#include <zephyr/kernel.h>
#include <zephyr/device.h>
#include <zephyr/drivers/pwm.h>

int main(void)
{
    const struct device *dev = DEVICE_DT_GET(DT_NODELABEL(pwm4));
    uint32_t t0 = k_cycle_get_32();
    printk("PWM dev=%s ready=%d\n", dev->name, device_is_ready(dev));
    uint32_t pulses[] = { 100, 250, 500, 750, 900, 100, 400, 600, 200, 800 };
    for (int i = 0; i < 10; i++) {
        int rc = pwm_set_cycles(dev, 1, 1000, pulses[i], 0);
        printk("PWM t=%u pulse=%u rc=%d\n", k_uptime_get_32(), pulses[i], rc);
        k_msleep(100);
    }
    printk("PWM done took_us=%u\n", k_cyc_to_us_floor32(k_cycle_get_32() - t0));
    return 0;
}
