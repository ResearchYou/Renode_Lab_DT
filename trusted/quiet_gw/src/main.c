/* Quiet gateway for the vg01 quiet run: both controllers come up and stay silent. */
#include <zephyr/device.h>
#include <zephyr/drivers/can.h>
#include <zephyr/kernel.h>
#include <zephyr/sys/printk.h>

static const struct device *const can_pt = DEVICE_DT_GET(DT_NODELABEL(can1));
static const struct device *const can_body = DEVICE_DT_GET(DT_NODELABEL(can2));

static void noop_rx(const struct device *dev, struct can_frame *frame, void *user_data)
{
    ARG_UNUSED(dev);
    ARG_UNUSED(frame);
    ARG_UNUSED(user_data);
}

int main(void)
{
    const struct can_filter all = {.id = 0u, .mask = 0u, .flags = 0u};
    int r1, r2;

    r1 = can_set_mode(can_pt, CAN_MODE_NORMAL);
    r1 = r1 == 0 ? can_add_rx_filter(can_pt, noop_rx, NULL, &all) : r1;
    r1 = r1 >= 0 ? can_start(can_pt) : r1;
    r2 = can_set_mode(can_body, CAN_MODE_NORMAL);
    r2 = r2 == 0 ? can_add_rx_filter(can_body, noop_rx, NULL, &all) : r2;
    r2 = r2 >= 0 ? can_start(can_body) : r2;
    printk("QUIET_GW boot pt=%d body=%d\n", r1, r2);
    for (;;) {
        k_sleep(K_SECONDS(1));
    }
    return 0;
}