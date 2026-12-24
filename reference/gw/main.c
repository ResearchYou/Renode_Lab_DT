/*
 * VanGate reference gateway (rules R1-R5, no diagnostics).
 *   can1 = powertrain bus, can2 = body bus.
 *   gw_e2e.c: validation state of one PT message (R1)
 *   gw_cluster.c: content of 0x300 and the 0x101 timeout/recovery state (R2/R3)
 *   gw_doors.c: content of 0x210 (R4)
 *   main.c: CAN RX callbacks, the 50 ms / 100 ms timers, the drop counters and the sender
 *           queues; every mutated line in the reference sources sits under #ifdef MUT_*.
 */
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include <zephyr/device.h>
#include <zephyr/drivers/can.h>
#include <zephyr/irq.h>
#include <zephyr/kernel.h>
#include <zephyr/sys/printk.h>

#include "gw_cluster.h"
#include "gw_doors.h"
#include "gw_e2e.h"
#include "vg_isotp.h"
#include "gw_uds.h"
#include "vangate_dbc.h"
#include "vg_codec.h"

#ifndef GW_PHASE_US
#define GW_PHASE_US 0
#endif
#define MS(ms) ((uint64_t)(ms) * 1000u)

static const struct device *const can_pt = DEVICE_DT_GET(DT_NODELABEL(can1));
static const struct device *const can_body = DEVICE_DT_GET(DT_NODELABEL(can2));

static gw_e2e_t e2e_101;
static gw_e2e_t e2e_110;
static gw_e2e_t e2e_130;
static gw_e2e_t e2e_1a0;
static gw_cluster_t cluster;
static gw_doors_t doors;
static uint8_t counter_300;
static uint32_t run_seed;
static gw_uds_t uds;
static vg_isotp_rx_t diag_rx;
static uint8_t diag_rx_buf[128];

struct diag_msg {
    uint8_t data[128];
    uint16_t len;
};
struct diag_fc {
    uint8_t data[8];
};

K_MSGQ_DEFINE(diag_req_q, sizeof(struct diag_msg), 8, 4);
K_MSGQ_DEFINE(diag_fc_q, sizeof(struct diag_fc), 8, 4);

struct out_msg {
    uint8_t to_body;
    uint32_t delay_ms;
    struct can_frame frame;
};

K_MSGQ_DEFINE(gw_queue, sizeof(struct out_msg), 512, 4);

static uint32_t tx_fail_pt;
static uint32_t tx_fail_body;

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

static uint64_t min_u64(uint64_t a, uint64_t b)
{
    return a < b ? a : b;
}

static int enqueue_frame(uint8_t to_body, const struct can_frame *frame, uint32_t delay_ms)
{
    struct out_msg msg = {.to_body = to_body, .delay_ms = delay_ms, .frame = *frame};

    return k_msgq_put(&gw_queue, &msg, K_NO_WAIT);
}

/* can_send takes a mutex, so every PT transmission and every echo/forward goes through this
 * thread.  The door-change delay mutant sleeps here before sending the queued frame. */
static void forward_thread(void *a, void *b, void *c)
{
    struct out_msg msg;

    ARG_UNUSED(a);
    ARG_UNUSED(b);
    ARG_UNUSED(c);
    for (;;) {
        if (k_msgq_get(&gw_queue, &msg, K_FOREVER) == 0) {
            const struct device *dev = msg.to_body ? can_body : can_pt;
            int rc;

            if (msg.delay_ms > 0u) {
                k_sleep(K_MSEC(msg.delay_ms));
            }
            /* A full transmit mailbox returns an error; retry instead of dropping the frame. */
            while ((rc = can_send(dev, &msg.frame, K_MSEC(5), NULL, NULL)) != 0) {
                if (msg.to_body) {
                    tx_fail_body++;
                } else {
                    tx_fail_pt++;
                }
                k_sleep(K_MSEC(1));
            }
        }
    }
}

K_THREAD_DEFINE(forward_tid, 4096, forward_thread, NULL, NULL, NULL, 5, 0, 0);

static void handle_pt_frame(const struct can_frame *frame)
{
    uint64_t t_us = now_us();
    unsigned int key = irq_lock();

    switch (frame->id) {
    case VG_MSG_VCU_SPEED_ID: {
        gw_e2e_result_t rc;

        if (gw_cluster_tick(&cluster, t_us)) {
            gw_e2e_reset(&e2e_101);
        }
        rc = gw_e2e_validate(&e2e_101, frame->dlc, VG_MSG_VCU_SPEED_DATA_ID, frame->data);

        if (rc == GW_E2E_OK) {
            vg_101_t m;

            (void)vg_unpack_101(frame->data, &m);
            gw_cluster_on_101(&cluster, t_us, m.veh_speed_x100);
        } else {
            gw_cluster_on_101_invalid(&cluster);
        }
        break;
    }
    case VG_MSG_ABS_WHEELS_ID:
#ifndef MUT_NO_DLC_CRC_130_1A0
        (void)gw_e2e_validate(&e2e_110, frame->dlc, VG_MSG_ABS_WHEELS_DATA_ID, frame->data);
#endif
        break;
    case VG_MSG_ABS_STATUS_ID:
#ifdef MUT_NO_DLC_CRC_130_1A0
    {
        vg_130_t m;

        (void)vg_unpack_130(frame->data, &m);
        gw_cluster_on_130(&cluster, m.brake_fault);
    }
#else
    {
        gw_e2e_result_t rc = gw_e2e_validate(&e2e_130, frame->dlc, VG_MSG_ABS_STATUS_DATA_ID,
                                             frame->data);

        if (rc == GW_E2E_OK) {
            vg_130_t m;

            (void)vg_unpack_130(frame->data, &m);
            gw_cluster_on_130(&cluster, m.brake_fault);
        }
    }
#endif
        break;
    case VG_MSG_BMS_STATUS_ID:
#ifdef MUT_NO_DLC_CRC_130_1A0
    {
        vg_1a0_t m;

        (void)vg_unpack_1a0(frame->data, &m);
        gw_cluster_on_1a0(&cluster, m.soc_x2, m.packv_x10, m.packi_x10);
    }
#else
    {
        gw_e2e_result_t rc = gw_e2e_validate(&e2e_1a0, frame->dlc, VG_MSG_BMS_STATUS_DATA_ID,
                                             frame->data);

        if (rc == GW_E2E_OK) {
            vg_1a0_t m;

            (void)vg_unpack_1a0(frame->data, &m);
            gw_cluster_on_1a0(&cluster, m.soc_x2, m.packv_x10, m.packi_x10);
        }
    }
#endif
        break;
    default:
        break;
    }
    irq_unlock(key);
}

static void on_pt(const struct device *dev, struct can_frame *frame, void *user_data)
{
    ARG_UNUSED(dev);
    ARG_UNUSED(user_data);
    handle_pt_frame(frame);
}

static void send_door_frame(uint32_t delay_ms)
{
    uint8_t data[8];
    unsigned int key = irq_lock();
    int rc = gw_doors_next_frame(&doors, data);
    struct can_frame out = {.id = VG_MSG_GW_DOORS_ID, .dlc = VG_FRAME_DLC, .flags = 0u};

    irq_unlock(key);
    if (rc == 0) {
        memcpy(out.data, data, 8u);
        (void)enqueue_frame(0u, &out, delay_ms);
    }
}

static void handle_diag_rx(const struct can_frame *frame);

static void on_body(const struct device *dev, struct can_frame *frame, void *user_data)
{
    ARG_UNUSED(dev);
    ARG_UNUSED(user_data);
#ifdef MUT_FORWARD_ALL
    (void)enqueue_frame(0u, frame, 0u);
#endif
#ifdef MUT_LEAK_310
    if (frame->id == VG_MSG_BCM_DOORS_ID) {
        (void)enqueue_frame(0u, frame, 0u);
    }
#endif
    if (frame->id == VG_MSG_DIAG_REQ_ID) {
        handle_diag_rx(frame);
    }
    if (frame->id == VG_MSG_BCM_DOORS_ID) {
#ifdef MUT_ECHO_BODY
        (void)enqueue_frame(1u, frame, 0u);
#endif
        if (frame->dlc == VG_FRAME_DLC) {
            vg_310_t in;
            bool changed;
            unsigned int key = irq_lock();

            (void)vg_unpack_310(frame->data, &in);
            changed = gw_doors_set(&doors, in.doors);
            irq_unlock(key);
            if (changed) {
#ifdef MUT_DOORS_30MS_LATE
                send_door_frame(30u);
#else
                send_door_frame(0u);
#endif
            }
        }
    }
#ifdef MUT_USE_BODY_PT_IDS
    if (frame->id == VG_MSG_VCU_SPEED_ID || frame->id == VG_MSG_ABS_STATUS_ID) {
        handle_pt_frame(frame);
    }
#endif
}


static void collect_drops(uint32_t drops[12])
{
    unsigned int key = irq_lock();

    drops[0] = e2e_101.drop_dlc;
    drops[1] = e2e_101.drop_crc;
    drops[2] = e2e_101.drop_counter;
    drops[3] = e2e_110.drop_dlc;
    drops[4] = e2e_110.drop_crc;
    drops[5] = e2e_110.drop_counter;
    drops[6] = e2e_130.drop_dlc;
    drops[7] = e2e_130.drop_crc;
    drops[8] = e2e_130.drop_counter;
    drops[9] = e2e_1a0.drop_dlc;
    drops[10] = e2e_1a0.drop_crc;
    drops[11] = e2e_1a0.drop_counter;
    irq_unlock(key);
}

static int send_diag_frame(uint8_t *data, uint8_t dlc)
{
    struct can_frame f = {.id = VG_MSG_DIAG_RESP_ID, .dlc = dlc, .flags = 0u};

    memcpy(f.data, data, dlc);
    while (can_send(can_body, &f, K_MSEC(5), NULL, NULL) != 0) {
        tx_fail_body++;
        k_sleep(K_MSEC(1));
    }
    return 0;
}

static void diag_thread(void *a, void *b, void *c)
{
    struct diag_msg req;

    ARG_UNUSED(a);
    ARG_UNUSED(b);
    ARG_UNUSED(c);
    for (;;) {
        if (k_msgq_get(&diag_req_q, &req, K_FOREVER) != 0) {
            continue;
        }
        uint32_t drops[12];
        uint8_t resp[128];
        uint16_t resp_len = 0u;
        vg_isotp_tx_t tx;
        uint8_t fdata[8];
        uint8_t dlc;

        collect_drops(drops);
        if (!gw_uds_handle(&uds, now_us(), req.data, req.len, drops, resp, sizeof(resp),
                           &resp_len) || resp_len == 0u) {
            continue;
        }
        vg_isotp_tx_init(&tx, resp, resp_len);
        while (vg_isotp_tx_next(&tx, fdata, &dlc)) {
            send_diag_frame(fdata, dlc);
            if (vg_isotp_tx_waiting_fc(&tx)) {
#ifdef MUT_ISOTP_FC_NOT_AWAITED
                tx.waiting_fc = false;
                tx.block_size = 0u;
                tx.stmin = 0u;
                continue;
#else
                struct diag_fc fc;
                int rc = 0;

                while (vg_isotp_tx_waiting_fc(&tx)) {
                    if (k_msgq_get(&diag_fc_q, &fc, K_MSEC(2000)) != 0) {
                        tx.active = false;
                        tx.done = true;
                        break;
                    }
                    rc = vg_isotp_tx_fc(&tx, fc.data);
                    if (rc < 0) {
                        break;
                    }
                }
                if (rc < 0 || !tx.active) {
                    break;
                }
                continue;
#endif
            }
            if (!vg_isotp_tx_done(&tx)) {
#ifdef MUT_ISOTP_IGNORES_STMIN
                uint32_t us = 0u;
#else
                uint32_t us = vg_isotp_stmin_us(tx.stmin);
#endif
                if (us > 0u) {
                    k_sleep(K_TIMEOUT_ABS_US(now_us() + us));
                }
            }
        }
    }
}

K_THREAD_DEFINE(diag_tid, 4096, diag_thread, NULL, NULL, NULL, 5, 0, 0);

static void handle_diag_rx(const struct can_frame *frame)
{
    bool send_fc = false;
    uint8_t fc[8];

    if (frame->dlc < 8u) {
        return;
    }
    if ((frame->data[0] >> 4) == 0x3u) {
        struct diag_fc msg;

        memcpy(msg.data, frame->data, 8u);
        (void)k_msgq_put(&diag_fc_q, &msg, K_NO_WAIT);
        return;
    }
    if (vg_isotp_rx_feed(&diag_rx, frame->dlc, frame->data, 0u, 10u, &send_fc, fc) == 1) {
        struct diag_msg msg;

        msg.len = diag_rx.total;
        memcpy(msg.data, diag_rx.buf, msg.len);
        (void)k_msgq_put(&diag_req_q, &msg, K_NO_WAIT);
    } else if (send_fc) {
        struct out_msg out;
        struct can_frame f = {.id = VG_MSG_DIAG_RESP_ID, .dlc = 8u, .flags = 0u};

        (void)fc;
        memcpy(f.data, fc, 8u);
        out.to_body = 1u;
        out.delay_ms = 0u;
        out.frame = f;
        (void)k_msgq_put(&gw_queue, &out, K_NO_WAIT);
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

static void print_drops(void)
{
    uint32_t d101_dlc, d101_crc, d101_cnt;
    uint32_t d110_dlc, d110_crc, d110_cnt;
    uint32_t d130_dlc, d130_crc, d130_cnt;
    uint32_t d1a0_dlc, d1a0_crc, d1a0_cnt;
    unsigned int key = irq_lock();

    d101_dlc = e2e_101.drop_dlc;
    d101_crc = e2e_101.drop_crc;
    d101_cnt = e2e_101.drop_counter;
    d110_dlc = e2e_110.drop_dlc;
    d110_crc = e2e_110.drop_crc;
    d110_cnt = e2e_110.drop_counter;
    d130_dlc = e2e_130.drop_dlc;
    d130_crc = e2e_130.drop_crc;
    d130_cnt = e2e_130.drop_counter;
    d1a0_dlc = e2e_1a0.drop_dlc;
    d1a0_crc = e2e_1a0.drop_crc;
    d1a0_cnt = e2e_1a0.drop_counter;
    irq_unlock(key);
    printk("GW drops 101 dlc=%lu crc=%lu counter=%lu 110 dlc=%lu crc=%lu counter=%lu "
           "130 dlc=%lu crc=%lu counter=%lu 1a0 dlc=%lu crc=%lu counter=%lu "
           "txfail_pt=%lu txfail_body=%lu\n",
           (unsigned long)d101_dlc, (unsigned long)d101_crc, (unsigned long)d101_cnt,
           (unsigned long)d110_dlc, (unsigned long)d110_crc, (unsigned long)d110_cnt,
           (unsigned long)d130_dlc, (unsigned long)d130_crc, (unsigned long)d130_cnt,
           (unsigned long)d1a0_dlc, (unsigned long)d1a0_crc, (unsigned long)d1a0_cnt,
           (unsigned long)tx_fail_pt, (unsigned long)tx_fail_body);
}

int main(void)
{
    int rc = start_both();
    uint64_t next300 = MS(50) + (uint64_t)GW_PHASE_US;
    uint64_t next210 = MS(100);
    uint64_t next_log = MS(1000);
#ifdef MUT_PERIOD_60MS
    const uint64_t period300 = MS(60);
#else
    const uint64_t period300 = MS(50);
#endif

    gw_e2e_init(&e2e_101);
    gw_e2e_init(&e2e_110);
    gw_e2e_init(&e2e_130);
    gw_e2e_init(&e2e_1a0);
    gw_cluster_init(&cluster);
    gw_doors_init(&doors);
    run_seed = *(volatile const uint32_t *)0x080FC004u;
    gw_uds_init(&uds, run_seed);
    vg_isotp_rx_init(&diag_rx, diag_rx_buf, sizeof(diag_rx_buf));
    counter_300 = 0u;
    printk("REF_GW boot rc=%d phase_us=%d\n", rc, (int)GW_PHASE_US);
    if (rc != 0) {
        for (;;) {
            k_sleep(K_SECONDS(1));
        }
    }
    for (;;) {
        uint64_t next = min_u64(next300, min_u64(next210, next_log));
        uint64_t now;

        wait_until(next);
        now = now_us();
        while (next300 <= now) {
            uint8_t data[8];
            vg_300_t m;
            bool timed_out;
            unsigned int key = irq_lock();

            timed_out = gw_cluster_build(&cluster, now, &m);
            if (timed_out) {
                gw_e2e_reset(&e2e_101);
            }
#ifndef MUT_COUNTER_300_STUCK
            counter_300 = (uint8_t)((counter_300 + 1u) & 0x0Fu);
#endif
            m.counter = counter_300;
            irq_unlock(key);
            if (vg_pack_300(data, &m) == 0) {
                struct can_frame f = {.id = VG_MSG_GW_CLUSTER_ID, .dlc = VG_FRAME_DLC,
                                      .flags = 0u};

                memcpy(f.data, data, 8u);
                while (can_send(can_body, &f, K_MSEC(5), NULL, NULL) != 0) {
                    tx_fail_body++;
                    k_sleep(K_MSEC(1));
                }
            }
            next300 += period300;
            now = now_us();
        }
        while (next210 <= now) {
#ifndef MUT_DOORS_CHANGE_ONLY
            send_door_frame(0u);
#endif
            next210 += MS(100);
            now = now_us();
        }
        if (next_log <= now) {
            print_drops();
            next_log += MS(1000);
            now = now_us();
        }
    }
    return 0;
}
