/* B1 probe firmware. TEST=1 single adc_read; 2 multi-channel sequence;
 * 3 bare poll + EOC interrupt; 4 continuous; 5 external/timer trigger;
 * 6 two adc_reads. Build with -DTEST=n. */
#include <zephyr/kernel.h>
#include <zephyr/device.h>
#include <zephyr/drivers/adc.h>
#include <zephyr/sys/sys_io.h>

#ifndef TEST
#define TEST 1
#endif

#define ADC1_BASE 0x40012000UL
#define RCC_APB2ENR 0x40023844UL
#define ADC_SR   0x00
#define ADC_CR1  0x04
#define ADC_CR2  0x08
#define ADC_SQR3 0x34
#define ADC_DR   0x4C

static void reg_setup(int ch)
{
    sys_write32(sys_read32(RCC_APB2ENR) | (1u << 8), RCC_APB2ENR);
    sys_write32((1u << 16), 0x40012308UL); /* ADC common CCR: PCLK/4 */
    sys_write32(0, ADC1_BASE + ADC_CR1);
    sys_write32(0, ADC1_BASE + ADC_CR2);
    sys_write32(ch & 0x1f, ADC1_BASE + ADC_SQR3);
    sys_write32(1u << 0, ADC1_BASE + ADC_CR2);
    k_msleep(1);
}

int main(void)
{
#if TEST == 1 || TEST == 6
    static const struct adc_dt_spec ch = ADC_DT_SPEC_GET(DT_PATH(zephyr_user));
    uint16_t sample = 0;
    struct adc_sequence seq = { .buffer = &sample, .buffer_size = sizeof(sample) };
    printk("T1 ready=%d setup=%d\n", adc_is_ready_dt(&ch), adc_channel_setup_dt(&ch));
    adc_sequence_init_dt(&ch, &seq);
    for (int n = 0; n < (TEST == 6 ? 6 : 10); n++) {
        uint32_t t0 = k_cycle_get_32();
        int rc = adc_read_dt(&ch, &seq);
        printk("T1 t=%u rc=%d v=%u took_us=%u\n", k_uptime_get_32(), rc, sample,
               k_cyc_to_us_floor32(k_cycle_get_32() - t0));
        k_msleep(TEST == 6 ? 1 : 10);
    }
#elif TEST == 2
    static const struct adc_dt_spec ch[3] = {
        ADC_DT_SPEC_GET_BY_IDX(DT_PATH(zephyr_user), 0),
        ADC_DT_SPEC_GET_BY_IDX(DT_PATH(zephyr_user), 1),
        ADC_DT_SPEC_GET_BY_IDX(DT_PATH(zephyr_user), 2),
    };
    uint16_t buf[3] = { 0, 0, 0 };
    struct adc_sequence seq = { .buffer = buf, .buffer_size = sizeof(buf) };
    for (int i = 0; i < 3; i++)
        printk("T2 setup[%d] ch=%d ready=%d rc=%d\n", i, ch[i].channel_id,
               adc_is_ready_dt(&ch[i]), adc_channel_setup_dt(&ch[i]));
    adc_sequence_init_dt(&ch[0], &seq);
    seq.channels = BIT(ch[0].channel_id) | BIT(ch[1].channel_id) | BIT(ch[2].channel_id);
    seq.buffer_size = sizeof(buf);
    uint32_t t0 = k_cycle_get_32();
    int rc = adc_read(ch[0].dev, &seq);
    printk("T2 rc=%d buf=%u,%u,%u took_us=%u\n", rc, buf[0], buf[1], buf[2],
           k_cyc_to_us_floor32(k_cycle_get_32() - t0));
#elif TEST == 3
    {
        static const struct adc_dt_spec cs = ADC_DT_SPEC_GET(DT_PATH(zephyr_user));
        adc_channel_setup_dt(&cs);
    }
    reg_setup(1);
    sys_write32((1u << 0) | (1u << 30), ADC1_BASE + ADC_CR2);
    uint32_t sr = 0;
    int i;
    for (i = 0; i < 100000; i++) {
        sr = sys_read32(ADC1_BASE + ADC_SR);
        if (sr & 2) break;
    }
    uint32_t dr = sys_read32(ADC1_BASE + ADC_DR);
    printk("T3 poll sr=%08x dr=%u loops=%d\n", sr, dr, i);
    printk("T3 done\n");
#elif TEST == 4
    {
        static const struct adc_dt_spec cs = ADC_DT_SPEC_GET(DT_PATH(zephyr_user));
        adc_channel_setup_dt(&cs);
    }
    reg_setup(1);
    sys_write32((1u << 1) | (1u << 0) | (1u << 30), ADC1_BASE + ADC_CR2);
    uint32_t v[4];
    uint32_t ts[4];
    for (int i = 0; i < 4; i++) {
        k_msleep(1);
        v[i] = sys_read32(ADC1_BASE + ADC_DR);
        ts[i] = k_uptime_get_32();
    }
    printk("T4 cont sr=%08x v=%u,%u,%u,%u t=%u,%u,%u,%u\n",
           sys_read32(ADC1_BASE + ADC_SR), v[0], v[1], v[2], v[3],
           ts[0], ts[1], ts[2], ts[3]);
#elif TEST == 5
    {
        static const struct adc_dt_spec cs = ADC_DT_SPEC_GET(DT_PATH(zephyr_user));
        adc_channel_setup_dt(&cs);
    }
    reg_setup(1);
    /* external trigger on rising edge, EXTSEL=6 (TIM2_TRGO), no SWSTART */
    sys_write32((1u << 28) | (6u << 24) | (1u << 0), ADC1_BASE + ADC_CR2);
    k_msleep(3);
    uint32_t sr = sys_read32(ADC1_BASE + ADC_SR);
    uint32_t dr = sys_read32(ADC1_BASE + ADC_DR);
    printk("T5 extreq sr=%08x dr=%u\n", sr, dr);
    /* now a SWSTART still works in the same config */
    sys_write32((1u << 28) | (6u << 24) | (1u << 0) | (1u << 30), ADC1_BASE + ADC_CR2);
    k_msleep(1);
    printk("T5 after_swstart sr=%08x dr=%u\n", sys_read32(ADC1_BASE + ADC_SR),
           sys_read32(ADC1_BASE + ADC_DR));
#elif TEST == 8
    static const struct adc_dt_spec ch = ADC_DT_SPEC_GET(DT_PATH(zephyr_user));
    uint16_t sample = 0;
    struct adc_sequence seq = { .buffer = &sample, .buffer_size = sizeof(sample) };
    struct k_poll_signal sig;
    k_poll_signal_init(&sig);
    adc_channel_setup_dt(&ch);
    adc_sequence_init_dt(&ch, &seq);
    int rc = adc_read_async(ch.dev, &seq, &sig);
    printk("T8 async rc=%d\n", rc);
    for (int i = 0; i < 100 && sig.signaled == 0; i++) k_msleep(1);
    printk("T8 signaled=%u result=%d sample=%u\n", sig.signaled, sig.result, sample);
#endif
    return 0;
}
