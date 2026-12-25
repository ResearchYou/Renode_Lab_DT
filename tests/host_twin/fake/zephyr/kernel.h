/* What a lock.c may want from Zephyr, for the twin: nothing that needs a kernel. */
#include <stdbool.h>
#include <stdint.h>
#include <string.h>
#define __noinline __attribute__((noinline))
#define ARG_UNUSED(x) (void)(x)
#define printk(...) ((void)0)
void twin_wait_us(uint32_t us);
#define k_busy_wait(us) twin_wait_us(us)
#define k_msleep(ms) twin_wait_us((ms) * 1000)
