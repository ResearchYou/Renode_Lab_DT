/*
 * VanGate trusted nodes n0 (VCU), n1 (BMS + ABS), n3 (body controller + cluster) and n4 (OBD
 * dongle) of the shift in SPEC section 5, without F4.  One ELF: the role word and the run seed
 * at flash 0x080FC000 / 0x080FC004 are written by the .resc after LoadELF.
 *
 * Every node logs its own TX, every frame it receives on its bus, every fault start and end,
 * and the physical truth when it changes, one complete printk per line, with true virtual time
 * in microseconds (the hardware cycle counter).
 */
#include <stdarg.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include <zephyr/device.h>
#include <zephyr/drivers/can.h>
#include <zephyr/irq.h>
#include <zephyr/kernel.h>
#include <zephyr/sys/printk.h>
#include <zephyr/sys/sys_io.h>

#include "shift.h"
#include "vangate_dbc.h"
#include "vg_codec.h"
#include "vg_isotp.h"
#include "gw_seedkey.h"

#define ROLE_ADDR 0x080FC000u
#define SEED_ADDR 0x080FC004u
#define LEVEL_ADDR 0x080FC008u
#define ROLE_VCU 0u
#define ROLE_BMS_ABS 1u
#define ROLE_BODY 3u
#define ROLE_DONGLE 4u

#define MS(ms) ((uint64_t)(ms) * 1000u)
#define F3_FAKE_BRAKE 1u

static const struct device *const can = DEVICE_DT_GET(DT_NODELABEL(can1));
static uint8_t node_role;
static uint32_t run_seed;
static uint8_t node_level;

struct uds_rx_msg {
    uint32_t id;
    uint64_t t_us;
    uint8_t dlc;
    uint8_t data[8];
};
K_MSGQ_DEFINE(uds_rx_q, sizeof(struct uds_rx_msg), 64, 4);

static uint64_t now_us(void)
{
    return k_cyc_to_us_floor64(k_cycle_get_64());
}

static void log_buf(const char *line)
{
    unsigned int key = irq_lock();

    printk("%s", line);
    irq_unlock(key);
}

static void log_line(const char *fmt, ...)
{
    char body[240];
    char out[256];
    va_list args;

    va_start(args, fmt);
    vsnprintf(body, sizeof(body), fmt, args);
    va_end(args);
    snprintf(out, sizeof(out), "N%u %s\n", node_role, body);
    log_buf(out);
}

static void to_hex(const uint8_t *data, uint8_t dlc, char out[17])
{
    for (uint8_t i = 0; i < dlc && i < 8u; i++) {
        snprintf(&out[2u * i], 3u, "%02x", data[i]);
    }
    out[2u * (dlc < 8u ? dlc : 8u)] = '\0';
}

static void can_rx(const struct device *dev, struct can_frame *frame, void *user_data)
{
    char hex[17];
    uint8_t dlc = frame->dlc > 8u ? 8u : frame->dlc;

    ARG_UNUSED(dev);
    ARG_UNUSED(user_data);
    to_hex(frame->data, dlc, hex);
    log_line("RX t=%llu id=0x%03x dlc=%u data=%s", (unsigned long long)now_us(), frame->id,
             (unsigned)dlc, hex);
    if (node_role == ROLE_DONGLE && frame->id == VG_MSG_DIAG_RESP_ID && dlc == 8u) {
        struct uds_rx_msg msg;

        msg.id = frame->id;
        msg.t_us = now_us();
        msg.dlc = dlc;
        memcpy(msg.data, frame->data, 8u);
        (void)k_msgq_put(&uds_rx_q, &msg, K_NO_WAIT);
    }
}

/*
 * The STM32 CAN controller has two receive FIFOs of three frames each.  The stock Zephyr
 * bxCAN driver routes every filter to FIFO 0 only, so a back-to-back burst of three frames
 * plus one ordinary frame in the same 100 us slot overflows FIFO 0 and drops a frame.
 * Keep the ordinary ids on FIFO 0 (Zephyr's filter list) and route 0x210 to FIFO 1 with one
 * raw filter bank served by our own RX1 interrupt: the two FIFOs then carry the traffic
 * without the FIFO-0 collision (vg03-burst1/2, vg03-leak310-check).
 */
#define CAN1_FMR 0x200u
#define CAN1_FA1R 0x21Cu
#define CAN1_FFA1R 0x214u
#define CAN1_F0R1 0x240u
#define CAN1_RF1R 0x010u
#define CAN1_RI1R 0x1C0u
#define CAN1_RDT1R 0x1C4u
#define CAN1_RL1R 0x1C8u
#define CAN1_RH1R 0x1CCu
#define CAN_BANK_FIFO1 13u /* last CAN1 filter bank (banks 14..27 belong to CAN2) */

static const uint32_t fifo0_ids[] = {
    0x101u, 0x110u, 0x130u, 0x1A0u, 0x300u, 0x310u, 0x7E0u, 0x7E8u,
};

static void can_rx1_isr(const void *arg)
{
    uintptr_t base = (uintptr_t)DT_REG_ADDR(DT_NODELABEL(can1));

    ARG_UNUSED(arg);
    while (sys_read32(base + CAN1_RF1R) & 0x03u) {
        uint32_t rir = sys_read32(base + CAN1_RI1R);
        uint32_t rdtr = sys_read32(base + CAN1_RDT1R);
        uint32_t rlr = sys_read32(base + CAN1_RL1R);
        uint32_t rhr = sys_read32(base + CAN1_RH1R);
        uint32_t id = (rir >> 21) & 0x7FFu;
        uint8_t data[8];
        uint8_t dlc = (uint8_t)(rdtr & 0x0Fu);
        char hex[17];

        for (uint8_t i = 0; i < 4u; i++) {
            data[i] = (uint8_t)((rlr >> (8u * i)) & 0xFFu);
            data[4u + i] = (uint8_t)((rhr >> (8u * i)) & 0xFFu);
        }
        if (dlc > 8u) {
            dlc = 8u;
        }
        to_hex(data, dlc, hex);
        log_line("RX t=%llu id=0x%03x dlc=%u data=%s", (unsigned long long)now_us(), id,
                 (unsigned)dlc, hex);
        sys_write32(1u << 5, base + CAN1_RF1R); /* RFOM: release the FIFO 1 output mailbox */
    }
}

static void setup_rx1_filter(void)
{
    uintptr_t base = (uintptr_t)DT_REG_ADDR(DT_NODELABEL(can1));
    uint32_t stid = 0x210u << 5; /* 0x210, IDE=0, RTR=0 */
    uint32_t mask = (0x7FFu << 5) | (1u << 4) | (1u << 3);

    sys_write32(sys_read32(base + CAN1_FMR) | 1u, base + CAN1_FMR); /* FINIT */
    /* Bank 27 stays in the reset 16-bit mask mode: pair 0 = 0x210 / 0x7FF. */
    sys_write32(stid | (mask << 16), base + CAN1_F0R1 + CAN_BANK_FIFO1 * 8u);
    sys_write32(stid | (mask << 16), base + CAN1_F0R1 + CAN_BANK_FIFO1 * 8u + 4u);
    sys_write32(sys_read32(base + CAN1_FFA1R) | (1u << CAN_BANK_FIFO1), base + CAN1_FFA1R);
    sys_write32(sys_read32(base + CAN1_FA1R) | (1u << CAN_BANK_FIFO1), base + CAN1_FA1R);
    sys_write32(sys_read32(base + CAN1_FMR) & ~1u, base + CAN1_FMR);
}

static int can_start_node(void)
{
    int rc;

    rc = can_set_mode(can, CAN_MODE_NORMAL);
    if (rc != 0) {
        return rc;
    }
    for (size_t i = 0; i < sizeof(fifo0_ids) / sizeof(fifo0_ids[0]); i++) {
        const struct can_filter f = {.id = fifo0_ids[i], .mask = 0x7FFu, .flags = 0u};

        rc = can_add_rx_filter(can, can_rx, NULL, &f);
        if (rc < 0) {
            return rc;
        }
    }
    rc = can_start(can);
    if (rc == 0) {
        setup_rx1_filter();
        IRQ_CONNECT(DT_IRQ_BY_NAME(DT_NODELABEL(can1), rx1, irq), 0, can_rx1_isr, NULL, 0);
        irq_enable(DT_IRQ_BY_NAME(DT_NODELABEL(can1), rx1, irq));
    }
    return rc;
}

static void tx_frame(uint32_t id, const uint8_t data[8])
{
    struct can_frame f = {.id = id, .dlc = VG_FRAME_DLC, .flags = 0u};
    char hex[17];
    int rc;

    memcpy(f.data, data, 8u);
    rc = can_send(can, &f, K_MSEC(5), NULL, NULL);
    to_hex(data, 8u, hex);
    if (rc == 0) {
        log_line("TX t=%llu id=0x%03x dlc=%u data=%s", (unsigned long long)now_us(), id,
                 (unsigned)VG_FRAME_DLC, hex);
    } else {
        log_line("TXERR t=%llu id=0x%03x rc=%d data=%s", (unsigned long long)now_us(), id, rc, hex);
    }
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

/* ---- n0: VCU, 0x101 every 10 ms from 0.2 s; F1 silent, F2 bad CRC and repeated counter ---- */

static void run_vcu(void)
{
    uint64_t next_tx = MS(200);
    uint32_t truth_idx = 1u;
    uint8_t counter = 0u;

    log_line("TRUTH t=%llu speed_x100=%u gear=%u rtd=%u", (unsigned long long)now_us(),
             (unsigned)vg_speed_table[0].speed_x100, (unsigned)vg_speed_table[0].gear,
             (unsigned)vg_speed_table[0].rtd);
    for (;;) {
        uint8_t data[8];
        uint16_t speed;
        uint8_t gear, rtd;

        wait_until(next_tx);
        uint64_t due = next_tx;
        next_tx += MS(10);
        uint32_t t_ms = (uint32_t)(due / 1000u);

        if (t_ms == VG_F1_START_MS) {
            log_line("FAULT t=%llu id=F1 phase=start", (unsigned long long)now_us());
        }
        if (t_ms == VG_F1_END_MS) {
            log_line("FAULT t=%llu id=F1 phase=end", (unsigned long long)now_us());
        }
        if (t_ms == VG_F2_START_MS) {
            log_line("FAULT t=%llu id=F2 phase=start", (unsigned long long)now_us());
        }
        if (t_ms == VG_F2_END_MS) {
            log_line("FAULT t=%llu id=F2 phase=end", (unsigned long long)now_us());
        }
        if (t_ms == VG_F9_START_MS) {
            log_line("FAULT t=%llu id=F9 phase=start", (unsigned long long)now_us());
        }
        if (t_ms == VG_F9_END_MS) {
            log_line("FAULT t=%llu id=F9 phase=end", (unsigned long long)now_us());
        }
        if (t_ms == VG_F10_START_MS) {
            log_line("FAULT t=%llu id=F10 phase=start", (unsigned long long)now_us());
        }
        if (t_ms == VG_F10_END_MS) {
            log_line("FAULT t=%llu id=F10 phase=end", (unsigned long long)now_us());
        }
        if (t_ms == VG_F11A_START_MS) {
            log_line("FAULT t=%llu id=F11a phase=start", (unsigned long long)now_us());
        }
        if (t_ms == VG_F11A_END_MS) {
            log_line("FAULT t=%llu id=F11a phase=end", (unsigned long long)now_us());
        }
        if (t_ms == VG_F11B_START_MS) {
            log_line("FAULT t=%llu id=F11b phase=start", (unsigned long long)now_us());
        }
        if (t_ms == VG_F11B_END_MS) {
            log_line("FAULT t=%llu id=F11b phase=end", (unsigned long long)now_us());
        }
        while (truth_idx < vg_speed_table_len && vg_speed_table[truth_idx].t_ms <= t_ms) {
            log_line("TRUTH t=%llu speed_x100=%u gear=%u rtd=%u", (unsigned long long)now_us(),
                     (unsigned)vg_speed_table[truth_idx].speed_x100,
                     (unsigned)vg_speed_table[truth_idx].gear,
                     (unsigned)vg_speed_table[truth_idx].rtd);
            truth_idx++;
        }
        if (t_ms >= VG_F1_START_MS && t_ms < VG_F1_END_MS) {
            continue;
        }
        vg_profile_at(t_ms, &speed, &gear, &rtd);
        if (t_ms >= VG_F2_START_MS && t_ms < VG_F2_END_MS) {
            const uint32_t bad_end = VG_F2_START_MS + VG_F2_BAD_CRC_COUNT * 10u;
            speed = (uint16_t)(speed + VG_F2_SPEED_OFFSET_X100);
            if (t_ms < bad_end) {
                counter = (uint8_t)((counter + 1u) & 0x0Fu);
            } else if (t_ms == bad_end) {
                counter = (uint8_t)((counter + 1u) & 0x0Fu);
            }
            vg_101_t m = {.counter = counter, .veh_speed_x100 = speed, .gear = gear,
                          .ready_to_drive = rtd};
            if (vg_pack_101(data, &m) == 0) {
                if (t_ms < bad_end) {
                    data[7] ^= 0xFFu;
                }
                tx_frame(VG_MSG_VCU_SPEED_ID, data);
            }
        } else {
            uint8_t step = 1u;
            bool bad_crc = false;
            bool send = true;

            if (t_ms >= VG_F9_START_MS && t_ms < VG_F9_END_MS) {
                if (t_ms < VG_F9_ALT_START_MS) {
                    send = false;
                } else if (((t_ms - VG_F9_ALT_START_MS) / 10u) % 2u == 1u) {
                    bad_crc = true;
                    speed = (uint16_t)(speed + VG_F9_SPEED_OFFSET_X100);
                }
            } else if (t_ms >= VG_F10_START_MS && t_ms < VG_F10_END_MS) {
                if ((t_ms - VG_F10_START_MS) % VG_F10_PERIOD_MS != 0u) {
                    send = false;
                }
            } else if (t_ms >= VG_F11A_START_MS && t_ms < VG_F11A_END_MS) {
                step = 2u;
            } else if (t_ms >= VG_F11B_START_MS && t_ms < VG_F11B_END_MS) {
                step = 3u;
                speed = (uint16_t)(speed + VG_F11B_SPEED_OFFSET_X100);
            }
            if (send) {
                vg_101_t m = {.counter = counter, .veh_speed_x100 = speed, .gear = gear,
                              .ready_to_drive = rtd};
                counter = (uint8_t)((counter + step) & 0x0Fu);
                m.counter = counter;
                if (vg_pack_101(data, &m) == 0) {
                    if (bad_crc) {
                        data[7] ^= 0xFFu;
                    }
                    tx_frame(VG_MSG_VCU_SPEED_ID, data);
                }
            }
        }
    }
}

/* ---- n1: BMS + ABS, 0x110 10 ms, 0x130 20 ms, 0x1A0 100 ms; F5 from 26.0 s ---- */

static void send_110(uint8_t *counter, uint32_t t_ms)
{
    uint8_t data[8];
    uint16_t speed;
    uint8_t gear, rtd;
    uint16_t wheel;

    vg_profile_at(t_ms, &speed, &gear, &rtd);
    wheel = (uint16_t)(speed / 5u); /* 0.01 km/h -> 0.05 km/h */
    *counter = (uint8_t)((*counter + 1u) & 0x0Fu);
    vg_110_t m = {.counter = *counter, .wheel_fl = wheel, .wheel_fr = wheel, .wheel_rl = wheel,
                  .wheel_rr = wheel};
    if (vg_pack_110(data, &m) == 0) {
        tx_frame(VG_MSG_ABS_WHEELS_ID, data);
    }
}

static void send_130(uint8_t *counter, uint32_t t_ms)
{
    uint8_t data[8];
    bool f6 = (t_ms >= VG_F6_START_MS && t_ms < VG_F6_END_MS);
    bool f6_abs = (t_ms >= VG_F6_ABS_START_MS && t_ms < VG_F6_ABS_END_MS);
    bool f8 = (t_ms >= VG_F8_START_MS && t_ms < VG_F8_END_MS);
    uint8_t brake = (f6 || f8) ? 1u : 0u;
    uint8_t abs = f6_abs ? 1u : 0u;

    if (t_ms == VG_F6_START_MS) {
        log_line("FAULT t=%llu id=F6 phase=start", (unsigned long long)now_us());
    }
    if (t_ms == VG_F6_END_MS) {
        log_line("FAULT t=%llu id=F6 phase=end", (unsigned long long)now_us());
    }
    if (t_ms == VG_F8_START_MS) {
        log_line("FAULT t=%llu id=F8 phase=start", (unsigned long long)now_us());
    }
    if (t_ms == VG_F8_END_MS) {
        log_line("FAULT t=%llu id=F8 phase=end", (unsigned long long)now_us());
    }
    if (!f8) {
        *counter = (uint8_t)((*counter + 1u) & 0x0Fu);
    }
    vg_130_t m = {.counter = *counter, .brake_fault = brake, .abs_active = abs};
    if (vg_pack_130(data, &m) == 0) {
        tx_frame(VG_MSG_ABS_STATUS_ID, data);
    }
}

static void send_1a0(uint8_t *counter, uint32_t t_ms)
{
    uint8_t data[8];
    bool f5 = (t_ms >= VG_F5_MS);
    bool f7 = (t_ms >= VG_F7_START_MS && t_ms < VG_F7_END_MS);
    uint8_t soc;
    int16_t packi;

    if (t_ms == VG_F7_START_MS) {
        log_line("FAULT t=%llu id=F7 phase=start", (unsigned long long)now_us());
    }
    if (t_ms == VG_F7_END_MS) {
        log_line("FAULT t=%llu id=F7 phase=end", (unsigned long long)now_us());
    }
    *counter = (uint8_t)((*counter + 1u) & 0x0Fu);
    if (f5) {
        soc = 19u;
        packi = -1800;
    } else {
        soc = vg_soc_x2_at(t_ms);
        packi = vg_packi_x10_at(t_ms);
    }
    if (f7) {
        soc = VG_F7_SOC_X2;
    }
    vg_1a0_t m = {.counter = *counter, .soc_x2 = soc, .packv_x10 = 3500u,
                  .packi_x10 = packi};
    if (vg_pack_1a0(data, &m) == 0) {
        if (f7) {
            data[7] ^= 0xFFu;
        }
        tx_frame(VG_MSG_BMS_STATUS_ID, data);
    }
}

static void run_bms_abs(void)
{
    uint64_t next110 = MS(200), next130 = MS(200), next1a0 = MS(200);
    uint64_t next_f5 = MS(VG_F5_MS);
    uint8_t c110 = 0u, c130 = 0u, c1a0 = 0u;

    for (;;) {
        uint64_t next = min_u64(min_u64(next110, next130), min_u64(next1a0, next_f5));
        uint64_t now;

        wait_until(next);
        now = now_us();
        if (next_f5 <= now) {
            log_line("FAULT t=%llu id=F5 phase=start", (unsigned long long)now_us());
            next_f5 = UINT64_MAX;
        }
        while (next110 <= now) {
            send_110(&c110, (uint32_t)(next110 / 1000u));
            next110 += MS(10);
            now = now_us();
        }
        while (next130 <= now) {
            send_130(&c130, (uint32_t)(next130 / 1000u));
            next130 += MS(20);
            now = now_us();
        }
        while (next1a0 <= now) {
            send_1a0(&c1a0, (uint32_t)(next1a0 / 1000u));
            next1a0 += MS(100);
            now = now_us();
        }
    }
}

/* ---- n3: body controller + cluster, 0x310 every 100 ms and the door truth ---- */

static void run_body(void)
{
    uint64_t next310 = MS(200);
    uint32_t door_idx = 1u;
    uint64_t next_door = vg_door_table[1].t_ms * 1000ull;
    uint8_t doors = 0u;

    log_line("TRUTH t=%llu doors=0x%x", (unsigned long long)now_us(), (unsigned)doors);
    for (;;) {
        uint64_t next = min_u64(next310, next_door);
        uint64_t now;

        wait_until(next);
        now = now_us();
        if (next_door <= now) {
            doors = vg_door_table[door_idx].doors;
            log_line("TRUTH t=%llu doors=0x%x", (unsigned long long)now_us(), (unsigned)doors);
            door_idx++;
            next_door = door_idx < vg_door_table_len ? vg_door_table[door_idx].t_ms * 1000ull
                                                      : UINT64_MAX;
            now = now_us();
        }
        while (next310 <= now) {
            uint8_t data[8];
            uint32_t t_ms = (uint32_t)(next310 / 1000u);
            vg_310_t m = {.doors = vg_doors_at(t_ms)};

            if (vg_pack_310(data, &m) == 0) {
                tx_frame(VG_MSG_BCM_DOORS_ID, data);
            }
            next310 += MS(100);
            now = now_us();
        }
    }
}

/* ---- n4: OBD dongle, F3 flood on the body bus 12.0-14.0 s every 1 ms ---- */


/* ---- n4 workshop tester: F4 UDS session over ISO-TP (16.0-24.0 s) ---- */

static void uds_log_tx(const uint8_t data[8])
{
    char hex[17];

    to_hex(data, 8u, hex);
    log_line("UDS t=%llu tx=%s", (unsigned long long)now_us(), hex);
}

static void uds_log_rx(const uint8_t data[8], uint64_t t_us)
{
    char hex[17];

    to_hex(data, 8u, hex);
    log_line("UDS t=%llu rx=%s", (unsigned long long)t_us, hex);
}

static int uds_send(const uint8_t data[8])
{
    struct can_frame f = {.id = VG_MSG_DIAG_REQ_ID, .dlc = 8u, .flags = 0u};
    int rc;

    memcpy(f.data, data, 8u);
    uds_log_tx(data);
    rc = can_send(can, &f, K_MSEC(5), NULL, NULL);
    return rc;
}

static int uds_wait_rx(struct uds_rx_msg *msg, uint32_t timeout_ms)
{
    return k_msgq_get(&uds_rx_q, msg, K_MSEC(timeout_ms));
}

/* One UDS request/response.  All requests are single frames; responses may be multi-frame
 * (FF + FC + CFs, FC block size 0 and STmin 5 ms). */
static int uds_request(const uint8_t *req, uint16_t req_len, uint8_t *resp, uint16_t resp_cap,
                       uint16_t *resp_len, uint64_t *first_rx_t, uint32_t *cf_gaps,
                       uint32_t *cf_gap_count)
{
    uint8_t frame[8];
    struct uds_rx_msg rx;
    uint64_t cf_times[32];
    unsigned cf_count = 0u;

    *resp_len = 0u;
    *cf_gap_count = 0u;
    if (first_rx_t) {
        *first_rx_t = 0u;
    }
    if (req_len > 7u) {
        return -1;
    }
    memset(frame, 0, sizeof(frame));
    frame[0] = (uint8_t)(req_len & 0x0Fu);
    memcpy(&frame[1], req, req_len);
    if (uds_send(frame) != 0) {
        return -2;
    }
    if (uds_wait_rx(&rx, 200u) != 0) {
        return -3;
    }
    uds_log_rx(rx.data, rx.t_us);
    if (first_rx_t) {
        *first_rx_t = rx.t_us;
    }
    {
        vg_isotp_rx_t isotp_rx;
        uint8_t assembled[128];
        bool send_fc = false;
        uint8_t fc[8];
        int r;

        vg_isotp_rx_init(&isotp_rx, assembled, sizeof(assembled));
        r = vg_isotp_rx_feed(&isotp_rx, rx.dlc, rx.data, 0u, 5u, &send_fc, fc);
        if (send_fc) {
            uint8_t fcf[8] = {0x30u, 0x00u, 0x05u, 0, 0, 0, 0, 0};

            if (uds_send(fcf) != 0) {
                return -2;
            }
        }
        while (r == 0) {
            if (uds_wait_rx(&rx, 200u) != 0) {
                return -3;
            }
            uds_log_rx(rx.data, rx.t_us);
            cf_times[cf_count < 32u ? cf_count : 31u] = rx.t_us;
            cf_count++;
            r = vg_isotp_rx_feed(&isotp_rx, rx.dlc, rx.data, 0u, 5u, &send_fc, fc);
            if (send_fc) {
                uint8_t fcf[8] = {0x30u, 0x00u, 0x05u, 0, 0, 0, 0, 0};

                if (uds_send(fcf) != 0) {
                    return -2;
                }
            }
        }
        if (r < 0) {
            return -4;
        }
        if (isotp_rx.total > resp_cap) {
            return -5;
        }
        memcpy(resp, assembled, isotp_rx.total);
        *resp_len = isotp_rx.total;
        for (unsigned i = 1u; i < cf_count && i < 32u; i++) {
            cf_gaps[(*cf_gap_count)++] = (uint32_t)(cf_times[i] - cf_times[i - 1u]);
        }
    }
    return 0;
}

static void uds_step_line(const char *step, const char *result, uint32_t *cf_gaps,
                          uint32_t cf_gap_count)
{
    char gaps[128];
    size_t pos = 0u;

    gaps[0] = '\0';
    for (uint32_t i = 0; i < cf_gap_count && i < 8u; i++) {
        int n = snprintf(&gaps[pos], sizeof(gaps) - pos, "%s%u", i ? "," : "",
                         (unsigned)cf_gaps[i]);
        if (n > 0 && (size_t)n < sizeof(gaps) - pos) {
            pos += (size_t)n;
        }
    }
    if (cf_gap_count > 0u) {
        log_line("UDS_STEP t=%llu step=%s result=%s cf_gaps_us=%s",
                 (unsigned long long)now_us(), step, result, gaps);
    } else {
        log_line("UDS_STEP t=%llu step=%s result=%s", (unsigned long long)now_us(), step,
                 result);
    }
}

static const char *nrc_result(const uint8_t *resp, uint16_t len, char *buf, size_t cap)
{
    if (len >= 3u && resp[0] == 0x7Fu) {
        snprintf(buf, cap, "nrc_%02x", (unsigned)resp[2]);
    } else if (len >= 1u && (resp[0] & 0x40u) != 0u) {
        snprintf(buf, cap, "ok");
    } else {
        snprintf(buf, cap, "err");
    }
    return buf;
}

static void run_tester(void)
{
    uint8_t resp[128];
    uint16_t resp_len;
    uint64_t first_rx;
    uint32_t cf_gaps[32];
    uint32_t cf_gap_count;
    char result[24];
    uint64_t last_request_t = 0u;
    uint64_t third_wrong_t = 0u;

    wait_until(MS(16000));
    /* 0x10 03 extended session */
    {
        const uint8_t req[] = {0x10u, 0x03u};

        if (uds_request(req, sizeof(req), resp, sizeof(resp), &resp_len, &first_rx,
                        cf_gaps, &cf_gap_count) == 0 && resp_len == 2u &&
            resp[0] == 0x50u && resp[1] == 0x03u) {
            uds_step_line("session_extended", "ok", cf_gaps, 0u);
        } else {
            uds_step_line("session_extended",
                          nrc_result(resp, resp_len, result, sizeof(result)), cf_gaps, 0u);
        }
    }
    k_sleep(K_MSEC(20));
    if (node_level != 1u) {
        /* 0x22 F190 VIN (multi-frame, level 2 only) */
        const uint8_t req[] = {0x22u, 0xF1u, 0x90u};

        last_request_t = now_us();
        if (uds_request(req, sizeof(req), resp, sizeof(resp), &resp_len, &first_rx,
                        cf_gaps, &cf_gap_count) == 0 && resp_len == 20u &&
            resp[0] == 0x62u && resp[1] == 0xF1u && resp[2] == 0x90u) {
            uds_step_line("read_vin", "ok", cf_gaps, cf_gap_count);
        } else {
            uds_step_line("read_vin",
                          nrc_result(resp, resp_len, result, sizeof(result)), cf_gaps,
                          cf_gap_count);
        }
        k_sleep(K_MSEC(20));
    }
    /* 0x22 F195 software version */
    {
        const uint8_t req[] = {0x22u, 0xF1u, 0x95u};

        last_request_t = now_us();
        if (uds_request(req, sizeof(req), resp, sizeof(resp), &resp_len, &first_rx,
                        cf_gaps, &cf_gap_count) == 0 && resp_len == 7u &&
            resp[0] == 0x62u && resp[1] == 0xF1u && resp[2] == 0x95u) {
            uds_step_line("read_f195", "ok", cf_gaps, 0u);
        } else {
            uds_step_line("read_f195",
                          nrc_result(resp, resp_len, result, sizeof(result)), cf_gaps, 0u);
        }
    }
    k_sleep(K_MSEC(20));
    if (node_level == 1u) {
        /* 0x22 unknown DID: NRC 0x31, level 1 only. */
        const uint8_t req[] = {0x22u, 0x12u, 0x34u};

        if (uds_request(req, sizeof(req), resp, sizeof(resp), &resp_len, &first_rx,
                        cf_gaps, &cf_gap_count) == 0 && resp_len == 3u && resp[0] == 0x7Fu &&
            resp[1] == 0x22u && resp[2] == 0x31u) {
            uds_step_line("read_unknown_did", "nrc_31", cf_gaps, 0u);
        } else {
            uds_step_line("read_unknown_did",
                          nrc_result(resp, resp_len, result, sizeof(result)), cf_gaps, 0u);
        }
        return;
    }
    /* 0x2E while extended but locked: NRC 0x33 */
    {
        const uint8_t req[] = {0x2Eu, 0xD0u, 0x10u, 0x00u, 0x05u};

        last_request_t = now_us();
        if (uds_request(req, sizeof(req), resp, sizeof(resp), &resp_len, &first_rx,
                        cf_gaps, &cf_gap_count) == 0 && resp_len >= 3u && resp[0] == 0x7Fu &&
            resp[2] == 0x33u) {
            uds_step_line("write_locked", "nrc_33", cf_gaps, 0u);
        } else {
            uds_step_line("write_locked",
                          nrc_result(resp, resp_len, result, sizeof(result)), cf_gaps, 0u);
        }
    }
    k_sleep(K_MSEC(20));
    /* Security: three wrong keys (35, 35, 36), then 37 during the 2 s delay. */
    for (unsigned attempt = 0u; attempt < 3u; attempt++) {
        const uint8_t seed_req[] = {0x27u, 0x01u};
        uint8_t key_req[7];
        uint32_t seed = 0u;
        uint32_t key;
        char step[24];

        last_request_t = now_us();
        if (uds_request(seed_req, sizeof(seed_req), resp, sizeof(resp), &resp_len,
                        &first_rx, cf_gaps, &cf_gap_count) != 0 || resp_len != 6u ||
            resp[0] != 0x67u || resp[1] != 0x01u) {
            snprintf(step, sizeof(step), "sec_wrong%u", attempt + 1u);
            uds_step_line(step, nrc_result(resp, resp_len, result, sizeof(result)), cf_gaps,
                          0u);
            continue;
        }
        seed = ((uint32_t)resp[2] << 24) | ((uint32_t)resp[3] << 16) |
               ((uint32_t)resp[4] << 8) | resp[5];
        key = gw_seedkey_compute(seed) ^ 0xA5A5A5A5u;
        key_req[0] = 0x27u;
        key_req[1] = 0x02u;
        key_req[2] = (uint8_t)(key >> 24);
        key_req[3] = (uint8_t)(key >> 16);
        key_req[4] = (uint8_t)(key >> 8);
        key_req[5] = (uint8_t)key;
        k_sleep(K_MSEC(10));
        last_request_t = now_us();
        (void)uds_request(key_req, 6u, resp, sizeof(resp), &resp_len, &first_rx, cf_gaps,
                          &cf_gap_count);
        snprintf(step, sizeof(step), "sec_wrong%u", attempt + 1u);
        if (resp_len >= 3u && resp[0] == 0x7Fu && resp[1] == 0x27u) {
            snprintf(result, sizeof(result), "nrc_%02x", (unsigned)resp[2]);
        } else if (resp_len >= 2u && resp[0] == 0x67u) {
            snprintf(result, sizeof(result), "ok");
        } else {
            snprintf(result, sizeof(result), "err");
        }
        uds_step_line(step, result, cf_gaps, 0u);
        if (attempt == 2u) {
            third_wrong_t = now_us();
        }
        k_sleep(K_MSEC(10));
    }
    {
        const uint8_t seed_req[] = {0x27u, 0x01u};

        last_request_t = now_us();
        (void)uds_request(seed_req, sizeof(seed_req), resp, sizeof(resp), &resp_len,
                          &first_rx, cf_gaps, &cf_gap_count);
        if (resp_len >= 3u && resp[0] == 0x7Fu && resp[2] == 0x37u) {
            uds_step_line("sec_during_delay", "nrc_37", cf_gaps, 0u);
        } else {
            uds_step_line("sec_during_delay",
                          nrc_result(resp, resp_len, result, sizeof(result)), cf_gaps, 0u);
        }
    }
    if (third_wrong_t > 0u) {
        wait_until(third_wrong_t + MS(2100));
    } else {
        k_sleep(K_MSEC(2100));
    }
    /* Unlock with the right key after the 2 s delay. */
    {
        const uint8_t seed_req[] = {0x27u, 0x01u};
        uint8_t key_req[7];
        uint32_t seed;

        last_request_t = now_us();
        if (uds_request(seed_req, sizeof(seed_req), resp, sizeof(resp), &resp_len,
                        &first_rx, cf_gaps, &cf_gap_count) == 0 && resp_len == 6u &&
            resp[0] == 0x67u && resp[1] == 0x01u) {
            uint32_t key;

            seed = ((uint32_t)resp[2] << 24) | ((uint32_t)resp[3] << 16) |
                   ((uint32_t)resp[4] << 8) | resp[5];
            key = gw_seedkey_compute(seed);
            key_req[0] = 0x27u;
            key_req[1] = 0x02u;
            key_req[2] = (uint8_t)(key >> 24);
            key_req[3] = (uint8_t)(key >> 16);
            key_req[4] = (uint8_t)(key >> 8);
            key_req[5] = (uint8_t)key;
            k_sleep(K_MSEC(10));
            last_request_t = now_us();
            (void)uds_request(key_req, 6u, resp, sizeof(resp), &resp_len, &first_rx,
                              cf_gaps, &cf_gap_count);
            if (resp_len == 2u && resp[0] == 0x67u && resp[1] == 0x02u) {
                uds_step_line("sec_unlock", "ok", cf_gaps, 0u);
            } else {
                uds_step_line("sec_unlock",
                              nrc_result(resp, resp_len, result, sizeof(result)), cf_gaps, 0u);
            }
        } else {
            uds_step_line("sec_unlock",
                          nrc_result(resp, resp_len, result, sizeof(result)), cf_gaps, 0u);
        }
    }
    k_sleep(K_MSEC(20));
    /* 0x2E D010 write in extended unlocked session */
    {
        const uint8_t req[] = {0x2Eu, 0xD0u, 0x10u, 0x00u, 0x05u};

        last_request_t = now_us();
        if (uds_request(req, sizeof(req), resp, sizeof(resp), &resp_len, &first_rx,
                        cf_gaps, &cf_gap_count) == 0 && resp_len == 3u && resp[0] == 0x6Eu &&
            resp[1] == 0xD0u && resp[2] == 0x10u) {
            uds_step_line("write_d010", "ok", cf_gaps, 0u);
        } else {
            uds_step_line("write_d010",
                          nrc_result(resp, resp_len, result, sizeof(result)), cf_gaps, 0u);
        }
    }
    k_sleep(K_MSEC(20));
    /* 0x22 D001 drop counters (multi-frame) */
    {
        const uint8_t req[] = {0x22u, 0xD0u, 0x01u};

        last_request_t = now_us();
        if (uds_request(req, sizeof(req), resp, sizeof(resp), &resp_len, &first_rx,
                        cf_gaps, &cf_gap_count) == 0 && resp_len == 51u &&
            resp[0] == 0x62u && resp[1] == 0xD0u && resp[2] == 0x01u) {
            uds_step_line("read_d001", "ok", cf_gaps, cf_gap_count);
        } else {
            uds_step_line("read_d001",
                          nrc_result(resp, resp_len, result, sizeof(result)), cf_gaps,
                          cf_gap_count);
        }
    }
    /* Silence longer than S3 (5 s), then a 0x2E that must be refused. */
    wait_until(last_request_t + MS(5200));
    {
        const uint8_t req[] = {0x2Eu, 0xD0u, 0x10u, 0x00u, 0x07u};

        if (uds_request(req, sizeof(req), resp, sizeof(resp), &resp_len, &first_rx,
                        cf_gaps, &cf_gap_count) == 0 && resp_len >= 3u && resp[0] == 0x7Fu &&
            (resp[2] == 0x7Fu || resp[2] == 0x33u)) {
            uds_step_line("write_after_s3",
                          resp[2] == 0x7Fu ? "nrc_7f" : "nrc_33", cf_gaps, 0u);
        } else {
            uds_step_line("write_after_s3",
                          nrc_result(resp, resp_len, result, sizeof(result)), cf_gaps, 0u);
        }
    }
}

static void run_dongle(void)
{
    struct vg_f3_fake fake;
    uint8_t c101 = 0u, c130 = 0u;
    uint64_t next_f3 = MS(VG_F3_START_MS);
    bool started = false;

    vg_f3_fake_values(run_seed, &fake);
    while (next_f3 < MS(VG_F3_END_MS)) {
        uint8_t d101[8], d130[8];

        wait_until(next_f3);
        if (!started) {
            started = true;
            log_line("FAULT t=%llu id=F3 phase=start", (unsigned long long)now_us());
        }
        c101 = (uint8_t)((c101 + 1u) & 0x0Fu);
        vg_101_t m101 = {.counter = c101, .veh_speed_x100 = fake.speed_x100, .gear = fake.gear,
                         .ready_to_drive = fake.rtd};
        if (vg_pack_101(d101, &m101) == 0) {
            tx_frame(VG_MSG_VCU_SPEED_ID, d101);
        }
        c130 = (uint8_t)((c130 + 1u) & 0x0Fu);
        vg_130_t m130 = {.counter = c130, .brake_fault = fake.brake_fault,
                         .abs_active = fake.abs_active};
        if (vg_pack_130(d130, &m130) == 0) {
            tx_frame(VG_MSG_ABS_STATUS_ID, d130);
        }
        next_f3 += MS(VG_F3_PERIOD_MS);
    }
    wait_until(MS(VG_F3_END_MS));
    log_line("FAULT t=%llu id=F3 phase=end", (unsigned long long)now_us());
    run_tester();
    for (;;) {
        k_sleep(K_SECONDS(1));
    }
}

int main(void)
{
    int rc;

    node_role = (uint8_t)(*(volatile const uint32_t *)ROLE_ADDR & 0xFFu);
    run_seed = *(volatile const uint32_t *)SEED_ADDR;
    node_level = (uint8_t)(*(volatile const uint32_t *)LEVEL_ADDR & 0xFFu);
    rc = can_start_node();
    log_line("BOOT t=%llu role=%u seed=%u level=%u can_rc=%d", (unsigned long long)now_us(),
             (unsigned)node_role, (unsigned)run_seed, (unsigned)node_level, rc);
    if (rc != 0 || !device_is_ready(can)) {
        log_line("CAN_ERR t=%llu rc=%d ready=%d", (unsigned long long)now_us(), rc,
                 device_is_ready(can));
        for (;;) {
            k_sleep(K_SECONDS(1));
        }
    }
    switch (node_role) {
    case ROLE_VCU:
        run_vcu();
        break;
    case ROLE_BMS_ABS:
        run_bms_abs();
        break;
    case ROLE_BODY:
        run_body();
        break;
    case ROLE_DONGLE:
        run_dongle();
        break;
    default:
        log_line("BAD_ROLE t=%llu", (unsigned long long)now_us());
        for (;;) {
            k_sleep(K_SECONDS(1));
        }
    }
    return 0;
}