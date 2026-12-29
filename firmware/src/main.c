#include <stdbool.h>
#include <stdint.h>

#include <zephyr/kernel.h>

#include "actions.h"
#include "bus_uart.h"
#include "registers.h"
#include "sched.h"
#include "transact.h"

#define SLICE_MAX_US 50000u /* no single sleep longer than this, so a due poll is not missed */
#define SLICE_MIN_US 1000u

static void online_lines(void)
{
    static bool known[MB_UNITS_MAX];
    uint64_t now = sched_now_us();

    for (uint8_t unit = 1u; unit < MB_UNITS_MAX; unit++) {
        bool online = sched_online(unit);

        if (known[unit] != online) {
            known[unit] = online;
            printk("PLC t=%llu unit=%u %s\n", (unsigned long long)now, unit, online ? "ONLINE" : "OFFLINE");
        }
    }
}

int main(void)
{
    if (bus_init() != 0) {
        printk("PLC BOOT_ERROR usart3 not ready\n");
        return 0;
    }
    tx_init();
    sched_init();
    k_sleep(K_MSEC(5));
    printk("PLC BOOT t=%llu speed=%u dose=%u\n", (unsigned long long)sched_now_us(), 70u, 180u);
    action_poll_tank();
    actions_boot();
    online_lines();

    for (;;) {
        uint64_t due = sched_due(); /* first: it holds a clock reading, and the clock moves on */
        uint64_t now = sched_now_us();

        if (due <= now) {
            (void)sched_run(due);
            online_lines();
            continue;
        }
        uint64_t wait = due - now;
        k_sleep(K_USEC(wait < SLICE_MIN_US ? SLICE_MIN_US : wait > SLICE_MAX_US ? SLICE_MAX_US : wait));
    }
}