/*
 * Burst probe gateway for Part 1a of vg03: every 100 ms it sends N frames back to back on
 * the powertrain bus, N = 2, 3, 4, 6, 8 in five 4 s phases, and logs every can_send return
 * code on the gateway's USART2.  The trusted receivers' logs then show how many arrived.
 */
#include <stdint.h>
#include <string.h>

#include <zephyr/device.h>
#include <zephyr/drivers/can.h>
#include <zephyr/kernel.h>
#include <zephyr/sys/printk.h>

#include "vangate_dbc.h"
#include "vg_codec.h"

#define MS(ms) ((uint64_t)(ms) * 1000u)

static const struct device *const can_pt = DEVICE_DT_GET(DT_NODELABEL(can1));
static const struct device *const can_body = DEVICE_DT_GET(DT_NODELABEL(can2));

static uint64_t now_us(void)
{
    return k_cyc_to_us_floor64(k_cycle_get_64());
}

static void wait_until(uint64_t due)
{
    if (now_us() < due) {
        k_sleep(K_TIMEOUT_ABS_US(due));
    }
}

int main(void)
{
    static const uint32_t sizes[5] = {2u, 3u, 4u, 6u, 8u};
    int rc;
    uint8_t counter = 0u;
    unsigned long ok = 0ul, fail = 0ul;

    rc = can_set_mode(can_pt, CAN_MODE_NORMAL);
    if (rc == 0) {
        rc = can_start(can_pt);
    }
    if (rc == 0) {
        rc = can_set_mode(can_body, CAN_MODE_NORMAL);
    }
    if (rc == 0) {
        rc = can_start(can_body);
    }
    printk("BURST_GW boot rc=%d\n", rc);
    if (rc != 0) {
        for (;;) {
            k_sleep(K_SECONDS(1));
        }
    }
    for (unsigned phase = 0; phase < 5u; phase++) {
        uint64_t t0 = MS(1000u + 4000u * phase);
        uint64_t t1 = t0 + MS(4000u);

        wait_until(t0);
        printk("BURST_PHASE t=%llu phase=%u n=%u start\n",
               (unsigned long long)now_us(), phase, (unsigned)sizes[phase]);
        for (uint64_t due = t0; due < t1; due += MS(100u)) {
            unsigned burst_fail = 0u;
            wait_until(due);
            for (uint32_t i = 0; i < sizes[phase]; i++) {
                uint8_t data[8];
                vg_210_t m = {.counter = counter, .doors = 0u};
                struct can_frame f = {.id = VG_MSG_GW_DOORS_ID, .dlc = VG_FRAME_DLC,
                                      .flags = 0u};

                counter = (uint8_t)((counter + 1u) & 0x0Fu);
                m.counter = counter;
                if (vg_pack_210(data, &m) == 0) {
                    memcpy(f.data, data, 8u);
                    int src = can_send(can_pt, &f, K_MSEC(5), NULL, NULL);
                    if (src == 0) {
                        ok++;
                    } else {
                        fail++;
                        burst_fail++;
                    }
                }
            }
            printk("BURST t=%llu phase=%u n=%u fail=%u ok=%lu failtotal=%lu\n",
                   (unsigned long long)now_us(), phase, (unsigned)sizes[phase], burst_fail,
                   ok, fail);
        }
        printk("BURST_PHASE t=%llu phase=%u n=%u end\n",
               (unsigned long long)now_us(), phase, (unsigned)sizes[phase]);
    }
    for (;;) {
        k_sleep(K_SECONDS(1));
    }
    return 0;
}