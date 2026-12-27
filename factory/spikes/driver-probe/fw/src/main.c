// Driver-probe firmware (drv01). One Zephyr application on stm32f4_disco; DRV_TEST selects the
// experiment (1..7) at build time.
#include <zephyr/kernel.h>
#include <zephyr/device.h>
#include <zephyr/drivers/i2c.h>
#include <zephyr/drivers/gpio.h>
#include <zephyr/sys/printk.h>

#ifndef DRV_TEST
#define DRV_TEST 1
#endif

#define PROBE_ADDR 0x38
#define ABSENT_ADDR 0x3C

#if DRV_TEST == 1
static const struct device *i2c;
int main(void)
{
    i2c = DEVICE_DT_GET(DT_NODELABEL(i2c1));
    printk("Q1 start i2c=%d\n", device_is_ready(i2c));
    uint8_t ptr = 0x04;
    uint8_t r[4] = {0};
    int ret = i2c_write_read(i2c, PROBE_ADDR, &ptr, 1, r, sizeof(r));
    printk("Q1 write_read ptr=04 ret=%d r=%02x %02x %02x %02x\n", ret, r[0], r[1], r[2], r[3]);

    uint8_t w[2] = {0x04, 0xA5};
    ret = i2c_write(i2c, w, 2, PROBE_ADDR);
    printk("Q1 write reg04=A5 ret=%d\n", ret);
    ptr = 0x04;
    ret = i2c_write_read(i2c, PROBE_ADDR, &ptr, 1, r, sizeof(r));
    printk("Q1 write_read_after ret=%d r=%02x %02x %02x %02x\n", ret, r[0], r[1], r[2], r[3]);

    uint8_t b[4] = {0};
    ret = i2c_burst_read(i2c, PROBE_ADDR, 0x06, b, sizeof(b));
    printk("Q1 burst_read start=06 ret=%d b=%02x %02x %02x %02x\n", ret, b[0], b[1], b[2], b[3]);
    uint8_t all[16] = {0};
    ret = i2c_burst_read(i2c, PROBE_ADDR, 0x00, all, sizeof(all));
    printk("Q1 burst16 ret=%d all=", ret);
    for(int i = 0; i < 16; i++) printk("%02x%s", all[i], i == 15 ? "\n" : " ");
    k_sleep(K_MSEC(20));
    printk("Q1 done\n");
    return 0;
}
#endif

#if DRV_TEST == 2
static const struct device *i2c;
int main(void)
{
    i2c = DEVICE_DT_GET(DT_NODELABEL(i2c1));
    printk("Q2 start\n");
    uint8_t w[2] = {0x02, 0x77};
    int ret = i2c_write(i2c, w, 2, PROBE_ADDR);
    printk("Q2 present_write ret=%d\n", ret);
    uint8_t ptr = 0x04, r[2] = {0};
    ret = i2c_write_read(i2c, ABSENT_ADDR, &ptr, 1, r, 2);
    printk("Q2 absent_addr_3c write_read ret=%d\n", ret);
    ret = i2c_write_read(i2c, PROBE_ADDR, &ptr, 1, r, 2);
    printk("Q2 present_write_read ret=%d r=%02x %02x\n", ret, r[0], r[1]);
    uint32_t c0 = k_cycle_get_32();
    ret = i2c_write(i2c, w, 2, PROBE_ADDR);
    uint32_t c1 = k_cycle_get_32();
    uint64_t dt = c1 - c0;
    uint32_t hz = sys_clock_hw_cycles_per_sec();
    printk("Q2 hold_write ret=%d cycles=%u us=%u\n", ret, (uint32_t)dt,
           hz ? (uint32_t)(dt * 1000000ULL / hz) : 0);
    k_sleep(K_MSEC(20));
    printk("Q2 done\n");
    return 0;
}
#endif

#if DRV_TEST == 3
static const struct device *i2c;
static const uint8_t status_reg = 0x01;
static int work_count;
K_SEM_DEFINE(done_sem, 0, 1);

static void probe_work_fn(struct k_work *work)
{
    ARG_UNUSED(work);
    uint8_t st = 0;
    int ret = i2c_write_read(i2c, PROBE_ADDR, &status_reg, 1, &st, 1);
    work_count++;
    printk("Q3 work %d status=%02x ret=%d\n", work_count, st, ret);
    k_sem_give(&done_sem);
    irq_enable(62);
}
K_WORK_DEFINE(probe_work, probe_work_fn);

static void probe_isr(const void *arg)
{
    ARG_UNUSED(arg);
    /* level line stays high until the work item reads STATUS: mask it while the work runs */
    irq_disable(62);
    k_work_submit(&probe_work);
}

int main(void)
{
    i2c = DEVICE_DT_GET(DT_NODELABEL(i2c1));
    printk("Q3 start i2c=%d\n", device_is_ready(i2c));
    IRQ_CONNECT(62, 2, probe_isr, NULL, 0);
    irq_enable(62);
    uint8_t w[2] = {0x00, 0x08};
    int ret = i2c_write(i2c, w, 2, PROBE_ADDR);
    printk("Q3 arm_events ret=%d\n", ret);
    k_sleep(K_MSEC(250));
    printk("Q3 done work_count=%d\n", work_count);
    k_sleep(K_MSEC(20));
    return 0;
}
#endif

#if DRV_TEST == 4
static const struct device *i2c;
static int read_status(uint8_t *st)
{
    uint8_t reg = 0x01;
    return i2c_write_read(i2c, PROBE_ADDR, &reg, 1, st, 1);
}
static int read_sample(uint8_t *s)
{
    return i2c_burst_read(i2c, PROBE_ADDR, 0x02, s, 1);
}
static int write_cmd(uint8_t cmd)
{
    uint8_t w[2] = {0x00, cmd};
    return i2c_write(i2c, w, 2, PROBE_ADDR);
}
int main(void)
{
    i2c = DEVICE_DT_GET(DT_NODELABEL(i2c1));
    printk("Q4 start\n");
    uint8_t st = 0, s = 0, s2 = 0, st2 = 0;
    int ret = write_cmd(0x01);
    printk("Q4 busy_write ret=%d\n", ret);
    read_status(&st);
    read_sample(&s);
    printk("Q4 t0 status=%02x sample=%02x\n", st, s);
    k_sleep(K_MSEC(4));
    read_status(&st);
    read_sample(&s2);
    printk("Q4 t4ms status=%02x sample=%02x\n", st, s2);
    k_sleep(K_MSEC(6));
    read_status(&st2);
    read_sample(&s2);
    printk("Q4 t10ms status=%02x sample=%02x\n", st2, s2);

    ret = write_cmd(0x02);
    printk("Q4 fifo_start ret=%d\n", ret);
    k_sleep(K_MSEC(95));
    uint8_t fst = 0;
    read_status(&fst);
    printk("Q4 fifo_after_95ms status=%02x count=%u overrun=%u\n", fst, (fst >> 4) & 0x0F, (fst >> 2) & 1);
    for(int i = 0; i < 8; i++)
    {
        uint8_t v = 0;
        i2c_burst_read(i2c, PROBE_ADDR, 0x03, &v, 1);
        printk("Q4 pop %d=%02x\n", i, v);
    }
    write_cmd(0x04);
    k_sleep(K_MSEC(20));
    printk("Q4 done\n");
    return 0;
}
#endif

#if DRV_TEST == 5
#include <zephyr/drivers/spi.h>
static const struct device *spi;
static const struct spi_config cfg = {
    .frequency = 1000000,
    .operation = SPI_OP_MODE_MASTER | SPI_WORD_SET(8) | SPI_TRANSFER_MSB,
    .slave = 0,
    .cs = SPI_CS_CONTROL_INIT(DT_NODELABEL(spi_probe_dev)),
};
int main(void)
{
    spi = DEVICE_DT_GET(DT_NODELABEL(spi1));
    printk("Q5 start spi=%d cs_is_gpio=%d cs_port=%s cs_pin=%d\n", device_is_ready(spi),
           cfg.cs.cs_is_gpio, cfg.cs.gpio.port ? cfg.cs.gpio.port->name : "null", cfg.cs.gpio.pin);
    const struct gpio_dt_spec cs_gpio = SPI_CS_GPIOS_DT_SPEC_GET(DT_NODELABEL(spi_probe_dev));
    int gret = gpio_pin_configure_dt(&cs_gpio, GPIO_OUTPUT_INACTIVE);
    printk("Q5 cs_configure ret=%d port=%d pin=%d\n", gret, cs_gpio.port ? 1 : 0, cs_gpio.pin);
    uint8_t tx1[4] = {0x03, 0x00, 0x00, 0x00};
    uint8_t rx1[4] = {0};
    struct spi_buf txb1 = {.buf = tx1, .len = 4};
    struct spi_buf rxb1 = {.buf = rx1, .len = 4};
    struct spi_buf_set txs1 = {.buffers = &txb1, .count = 1};
    struct spi_buf_set rxs1 = {.buffers = &rxb1, .count = 1};
    int ret = spi_transceive(spi, &cfg, &txs1, &rxs1);
    printk("Q5 one_frame ret=%d rx=%02x %02x %02x %02x\n", ret, rx1[0], rx1[1], rx1[2], rx1[3]);
    k_sleep(K_MSEC(5));

    uint8_t tx2[2] = {0x03, 0x00};
    uint8_t rx2[2] = {0};
    struct spi_buf txb2 = {.buf = tx2, .len = 2};
    struct spi_buf rxb2 = {.buf = rx2, .len = 2};
    struct spi_buf_set txs2 = {.buffers = &txb2, .count = 1};
    struct spi_buf_set rxs2 = {.buffers = &rxb2, .count = 1};
    ret = spi_transceive(spi, &cfg, &txs2, &rxs2);
    printk("Q5 split_frame1 ret=%d rx=%02x %02x\n", ret, rx2[0], rx2[1]);
    k_sleep(K_MSEC(5));
    uint8_t tx3[2] = {0x03, 0x00};
    uint8_t rx3[2] = {0};
    struct spi_buf txb3 = {.buf = tx3, .len = 2};
    struct spi_buf rxb3 = {.buf = rx3, .len = 2};
    struct spi_buf_set txs3 = {.buffers = &txb3, .count = 1};
    struct spi_buf_set rxs3 = {.buffers = &rxb3, .count = 1};
    ret = spi_transceive(spi, &cfg, &txs3, &rxs3);
    printk("Q5 split_frame2 ret=%d rx=%02x %02x\n", ret, rx3[0], rx3[1]);
    k_sleep(K_MSEC(20));
    printk("Q5 done\n");
    return 0;
}
#endif

#if DRV_TEST == 6
static const struct device *i2c;
static void one_speed(uint32_t speed, const char *name)
{
    int cret = i2c_configure(i2c, I2C_MODE_CONTROLLER | I2C_SPEED_SET(speed));
    uint8_t b[16] = {0};
    uint32_t t0 = k_cycle_get_32();
    int ret = i2c_burst_read(i2c, PROBE_ADDR, 0x04, b, sizeof(b));
    uint32_t t1 = k_cycle_get_32();
    uint64_t dt = t1 - t0;
    uint32_t hz = sys_clock_hw_cycles_per_sec();
    printk("Q6 %s cfg=%d ret=%d cycles=%u us=%u b0=%02x b15=%02x\n", name, cret, ret,
           (uint32_t)dt, hz ? (uint32_t)(dt * 1000000ULL / hz) : 0, b[0], b[15]);
}
int main(void)
{
    i2c = DEVICE_DT_GET(DT_NODELABEL(i2c1));
    printk("Q6 start\n");
    one_speed(I2C_SPEED_STANDARD, "standard_100k");
    k_sleep(K_MSEC(5));
    one_speed(I2C_SPEED_FAST, "fast_400k");
    k_sleep(K_MSEC(20));
    printk("Q6 done\n");
    return 0;
}
#endif

#if DRV_TEST == 7
static const struct device *i2c;
int main(void)
{
    i2c = DEVICE_DT_GET(DT_NODELABEL(i2c1));
    printk("Q7 start\n");
    int bad = 0;
    int64_t next = k_uptime_get();
    uint32_t t0 = k_cycle_get_32();
    for(int i = 0; i < 3000; i++)
    {
        uint8_t reg = 0x04, v = 0;
        int ret = i2c_write_read(i2c, PROBE_ADDR, &reg, 1, &v, 1);
        if(ret != 0) bad++;
        if(i == 0 || i == 2999) printk("Q7 i=%d ret=%d v=%02x t=%lld\n", i, ret, v, k_uptime_get());
        next += 10;
        k_sleep(K_TIMEOUT_ABS_MS(next));
    }
    uint32_t t1 = k_cycle_get_32();
    uint64_t dt = t1 - t0;
    uint32_t hz = sys_clock_hw_cycles_per_sec();
    printk("Q7 done bad=%d cycles=%u us=%u\n", bad, (uint32_t)dt,
           hz ? (uint32_t)(dt * 1000000ULL / hz) : 0);
    return 0;
}
#endif