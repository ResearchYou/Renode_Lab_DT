/* Provided SkyPatch board sensor (not a participant file): a good build delivers a reading
 * after 1 s; the SP_APP_BAD build never delivers one and prints APP sensor=dead. */
#include "sensor.h"

#include <zephyr/kernel.h>

static volatile bool sensor_ok;

#ifndef SP_PART_A
static void sensor_thread(void *a, void *b, void *c)
{
    ARG_UNUSED(a);
    ARG_UNUSED(b);
    ARG_UNUSED(c);
    k_sleep(K_MSEC(1000));
    sensor_ok = true;
    printk("APP sensor=ok\n");
}

K_THREAD_STACK_DEFINE(sensor_stack, 1024);
static struct k_thread sensor_tid;
#endif

void sensor_start(void)
{
    sensor_ok = false;
#ifdef SP_APP_BAD
    printk("APP sensor=dead\n");
#else
#ifndef SP_PART_A
    k_thread_create(&sensor_tid, sensor_stack, K_THREAD_STACK_SIZEOF(sensor_stack),
                    sensor_thread, NULL, NULL, NULL, K_PRIO_PREEMPT(4), 0, K_NO_WAIT);
#endif
#endif
}

bool sensor_ready(void)
{
    return sensor_ok;
}
