// TimeCage probe firmware (sk03). One Zephyr application on stm32f4_disco:
//   TC_MODE=1  Q1: 100 x {raise pin0, work(1000|10000|100000), lower pin0, sleep 50 ms}
//                   for the three loop lengths in sequence.
//   TC_MODE=2  Q3/Q4: four fixed-priority threads, periods 10/20/50/100 ms, k_sleep until
//                   absolute ticks on a 2 kHz (500 us) tick, each with its own pin (0..3)
//                   and a work loop of about a tenth of its period. TC_OVERRUN=1 makes the
//                   50 ms job's loop four times longer every 20th release. TC_SAME_PRIO=1
//                   puts all four at the same priority.
#include <zephyr/kernel.h>
#include <zephyr/device.h>
#include <zephyr/drivers/gpio.h>
#include <zephyr/sys/printk.h>

#ifndef TC_MODE
#define TC_MODE 1
#endif
#ifndef TC_ITERS_1MS
#define TC_ITERS_1MS 33000
#endif
#ifndef TC_OVERRUN
#define TC_OVERRUN 0
#endif
#ifndef TC_SAME_PRIO
#define TC_SAME_PRIO 0
#endif
#ifndef TC_VSEC
#define TC_VSEC 10
#endif

static const struct device *gpiob;
static volatile uint32_t tc_sink;

static __attribute__((noinline)) uint32_t work(uint32_t n)
{
    uint32_t a = 0x12345678u;
    for(uint32_t i = 0; i < n; i++)
    {
        a = a * 1664525u + 1013904223u + i;
    }
    tc_sink = a;
    return a;
}

static void pins_init(void)
{
    gpiob = DEVICE_DT_GET(DT_NODELABEL(gpiob));
    for(int i = 0; i < 4; i++)
    {
        gpio_pin_configure(gpiob, i, GPIO_OUTPUT_INACTIVE | GPIO_ACTIVE_HIGH);
    }
}

#if TC_MODE == 1
int main(void)
{
    pins_init();
    static const uint32_t lengths[3] = { 1000u, 10000u, 100000u };
    k_sleep(K_MSEC(20));
    for(int ph = 0; ph < 3; ph++)
    {
        uint32_t n = lengths[ph];
        printk("Q1 phase=%d L=%u start t=%lld\n", ph, n, k_uptime_ticks());
        for(int rep = 0; rep < 100; rep++)
        {
            gpio_pin_set(gpiob, 0, 1);
            work(n);
            gpio_pin_set(gpiob, 0, 0);
            k_sleep(K_MSEC(50));
        }
        printk("Q1 phase=%d L=%u done t=%lld\n", ph, n, k_uptime_ticks());
    }
    printk("Q1 done\n");
    k_sleep(K_MSEC(20));
    return 0;
}
#endif

#if TC_MODE == 2
struct tc_job
{
    int pin;
    uint32_t period_ms;
    uint32_t iters;
    int prio;
    int64_t start_tick;
    int64_t end_tick;
    int starts;
};

static struct tc_job jobs[4];
static struct k_thread threads[4];
static K_THREAD_STACK_ARRAY_DEFINE(stacks, 4, 2048);

static void job_entry(void *p1, void *p2, void *p3)
{
    ARG_UNUSED(p2);
    ARG_UNUSED(p3);
    struct tc_job *j = p1;
    int64_t period_ticks = (int64_t)j->period_ms * 2; /* 500 us tick */
    int64_t next = j->start_tick;
    int rel = 0;
    while(next < j->end_tick)
    {
        k_sleep(K_TIMEOUT_ABS_TICKS(next));
        uint32_t n = j->iters;
#if TC_OVERRUN
        if(j->period_ms == 50 && rel > 0 && (rel % 20) == 0)
        {
            n = j->iters * 4;
        }
#endif
        gpio_pin_set(gpiob, j->pin, 1);
        work(n);
        gpio_pin_set(gpiob, j->pin, 0);
        rel++;
        j->starts = rel;
        next += period_ticks;
    }
    printk("TC job pin=%d period=%u starts=%d\n", j->pin, j->period_ms, j->starts);
    return;
}

int main(void)
{
    pins_init();
    int64_t now = k_uptime_ticks();
    /* common epoch on a 100 ms (200 tick) boundary, 200-300 ms from now */
    int64_t start_tick = ((now + 199) / 200) * 200 + 200;
    int64_t end_tick = start_tick + (int64_t)TC_VSEC * 2000;
    static const uint32_t periods[4] = { 10u, 20u, 50u, 100u };
    static const uint32_t scales[4] = { 1u, 2u, 5u, 10u };
    /* Zephyr 4.4: negative priorities are cooperative; preemptible priorities run
     * from 0 (highest) to CONFIG_NUM_PREEMPT_PRIORITIES-1. Main is priority 0;
     * jobs use 1..4 so the shortest period preempts the longer ones. */
#if TC_SAME_PRIO
    static const int prios[4] = { 2, 2, 2, 2 };
#else
    static const int prios[4] = { 1, 2, 3, 4 };
#endif
    printk("TC start_tick=%lld end_tick=%lld overrun=%d same_prio=%d vsec=%d iters1ms=%u\n",
           start_tick, end_tick, TC_OVERRUN, TC_SAME_PRIO, TC_VSEC, (unsigned)TC_ITERS_1MS);
    for(int i = 0; i < 4; i++)
    {
        jobs[i].pin = i;
        jobs[i].period_ms = periods[i];
        jobs[i].iters = (uint32_t)((uint64_t)TC_ITERS_1MS * scales[i]);
        jobs[i].prio = prios[i];
        jobs[i].start_tick = start_tick;
        jobs[i].end_tick = end_tick;
        jobs[i].starts = 0;
        k_thread_create(&threads[i], stacks[i], K_THREAD_STACK_SIZEOF(stacks[i]),
                        job_entry, &jobs[i], NULL, NULL, prios[i], 0, K_NO_WAIT);
        k_thread_name_set(&threads[i], "tc_job");
    }
    k_sleep(K_TIMEOUT_ABS_TICKS(end_tick + 400));
    printk("TC done\n");
    k_sleep(K_MSEC(20));
    return 0;
}
#endif