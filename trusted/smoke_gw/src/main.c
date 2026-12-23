/*
 * Smoke gateway for the trusted side: not a reference gateway.
 * - every 50 ms sends 0x300 on the body bus from the latest 0x101, 0x1A0 and 0x130, with no
 *   validation and no timeout;
 * - turns every 0x310 from the body bus into a 0x210 on the powertrain bus with counter + CRC;
 * - LEAKY=1: also forwards every body frame to the powertrain bus unchanged.
 */
#include <stdbool.h>
#include <stdint.h>
#include <string.h>

#include <zephyr/device.h>
#include <zephyr/drivers/can.h>
#include <zephyr/irq.h>
#include <zephyr/kernel.h>
#include <zephyr/sys/printk.h>

#include "vangate_dbc.h"
#include "vg_codec.h"

#ifndef LEAKY
#define LEAKY 0
#endif

#define MS(ms) ((uint64_t)(ms) * 1000u)

static const struct device *const can_pt = DEVICE_DT_GET(DT_NODELABEL(can1));
static const struct device *const can_body = DEVICE_DT_GET(DT_NODELABEL(can2));

static volatile uint16_t latest_speed_x100;
static volatile uint8_t latest_gear;
static volatile uint8_t latest_rtd;
static volatile uint8_t latest_brake_fault;
static volatile uint8_t latest_soc_x2;
static volatile bool has_101;
static uint8_t counter_210;
static uint8_t counter_300;

struct out_msg {
    uint8_t to_body;
    struct can_frame frame;
};

K_MSGQ_DEFINE(gw_queue, sizeof(struct out_msg), 256, 4);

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

/* can_send cannot run in an ISR with this Zephyr driver (it takes a mutex), so RX callbacks
 * enqueue and the forwarding thread sends. */
static int enqueue_pt(const struct can_frame *frame)
{
    struct out_msg msg = {.to_body = 0u, .frame = *frame};

    return k_msgq_put(&gw_queue, &msg, K_NO_WAIT);
}

static void forward_thread(void *a, void *b, void *c)
{
    struct out_msg msg;

    ARG_UNUSED(a);
    ARG_UNUSED(b);
    ARG_UNUSED(c);
    for (;;) {
        if (k_msgq_get(&gw_queue, &msg, K_FOREVER) == 0) {
            const struct device *dev = msg.to_body ? can_body : can_pt;

            (void)can_send(dev, &msg.frame, K_MSEC(5), NULL, NULL);
        }
    }
}

K_THREAD_DEFINE(forward_tid, 4096, forward_thread, NULL, NULL, NULL, 5, 0, 0);

static void on_pt(const struct device *dev, struct can_frame *frame, void *user_data)
{
    ARG_UNUSED(dev);
    ARG_UNUSED(user_data);
    if (frame->dlc < VG_FRAME_DLC) {
        return;
    }
    if (frame->id == VG_MSG_VCU_SPEED_ID) {
        vg_101_t m;
        (void)vg_unpack_101(frame->data, &m);
        latest_speed_x100 = m.veh_speed_x100;
        latest_gear = m.gear;
        latest_rtd = m.ready_to_drive;
        has_101 = true;
    } else if (frame->id == VG_MSG_ABS_STATUS_ID) {
        vg_130_t m;
        (void)vg_unpack_130(frame->data, &m);
        latest_brake_fault = m.brake_fault;
    } else if (frame->id == VG_MSG_BMS_STATUS_ID) {
        vg_1a0_t m;
        (void)vg_unpack_1a0(frame->data, &m);
        latest_soc_x2 = m.soc_x2;
    }
}

static void on_body(const struct device *dev, struct can_frame *frame, void *user_data)
{
    uint8_t d210[8];

    ARG_UNUSED(dev);
    ARG_UNUSED(user_data);
#if LEAKY
    (void)enqueue_pt(frame);
#endif
    if (frame->id == VG_MSG_BCM_DOORS_ID && frame->dlc >= VG_FRAME_DLC) {
        vg_310_t in;
        vg_210_t out;
        struct can_frame out_frame = {.id = VG_MSG_GW_DOORS_ID, .dlc = VG_FRAME_DLC, .flags = 0u};

        (void)vg_unpack_310(frame->data, &in);
        counter_210 = (uint8_t)((counter_210 + 1u) & 0x0Fu);
        out.counter = counter_210;
        out.doors = in.doors;
        if (vg_pack_210(d210, &out) == 0) {
            memcpy(out_frame.data, d210, 8u);
            (void)enqueue_pt(&out_frame);
        }
    }
}

static int start_both(void)
{
    const struct can_filter all = {.id = 0u, .mask = 0u, .flags = 0u};
    int rc;

    rc = can_set_mode(can_pt, CAN_MODE_NORMAL);
    if (rc != 0) {
        return rc;
    }
    rc = can_add_rx_filter(can_pt, on_pt, NULL, &all);
    if (rc < 0) {
        return rc;
    }
    rc = can_start(can_pt);
    if (rc != 0) {
        return rc;
    }
    rc = can_set_mode(can_body, CAN_MODE_NORMAL);
    if (rc != 0) {
        return rc;
    }
    rc = can_add_rx_filter(can_body, on_body, NULL, &all);
    if (rc < 0) {
        return rc;
    }
    return can_start(can_body);
}

int main(void)
{
    int rc = start_both();
    uint64_t next300 = MS(100);

    printk("SMOKE_GW boot rc=%d leaky=%d\n", rc, LEAKY);
    if (rc != 0) {
        for (;;) {
            k_sleep(K_SECONDS(1));
        }
    }
    for (;;) {
        uint8_t d[8];
        uint16_t speed;
        uint8_t soc;
        uint8_t has101;
        uint8_t brake;
        vg_300_t m;

        wait_until(next300);
        next300 += MS(50);
        unsigned int key = irq_lock();

        speed = latest_speed_x100;
        soc = latest_soc_x2;
        has101 = has_101 ? 1u : 0u;
        brake = latest_brake_fault;
        irq_unlock(key);
        counter_300 = (uint8_t)((counter_300 + 1u) & 0x0Fu);
        m.counter = counter_300;
        m.disp_speed_x10 = (uint16_t)((speed + 5u) / 10u > 4095u ? 4095u : (speed + 5u) / 10u);
        m.soc_pct = (uint8_t)((soc + 1u) / 2u > 127u ? 127u : (soc + 1u) / 2u);
        m.speed_valid = has101;
        m.brake_warn = brake ? 1u : 0u;
        m.batt_low = soc < 20u ? 1u : 0u;
        m.pack_power_kw = 0;
        if (vg_pack_300(d, &m) == 0) {
            struct can_frame f = {.id = VG_MSG_GW_CLUSTER_ID, .dlc = VG_FRAME_DLC, .flags = 0u};

            memcpy(f.data, d, 8u);
            (void)can_send(can_body, &f, K_MSEC(5), NULL, NULL);
        }
    }
    return 0;
}