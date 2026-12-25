/*
 * VanGate trusted nodes n0 (VCU), n1 (BMS + ABS), n3 (body controller + cluster) and n4 (OBD
 * dongle) of the shift.  One ELF: the role word and the run seed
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
    /* The shift's clock: the same on every trusted node, vg_plan.base_us behind virtual time. */
    uint64_t t = k_cyc_to_us_floor64(k_cycle_get_64());

    return t > vg_plan.base_us ? t - vg_plan.base_us : 0u;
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
 * without the FIFO-0 collision.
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

static void tx_frame_dlc(uint32_t id, const uint8_t data[8], uint8_t dlc)
{
    struct can_frame f = {.id = id, .dlc = dlc, .flags = 0u};
    char hex[17];
    int rc;

    memcpy(f.data, data, dlc);
    rc = can_send(can, &f, K_MSEC(5), NULL, NULL);
    to_hex(data, dlc, hex);
    if (rc == 0) {
        log_line("TX t=%llu id=0x%03x dlc=%u data=%s", (unsigned long long)now_us(), id,
                 (unsigned)dlc, hex);
    } else {
        log_line("TXERR t=%llu id=0x%03x rc=%d data=%s", (unsigned long long)now_us(), id, rc, hex);
    }
}

static void tx_frame(uint32_t id, const uint8_t data[8])
{
    tx_frame_dlc(id, data, VG_FRAME_DLC);
}

static void wait_until(uint64_t due)
{
    if (now_us() < due) {
        k_sleep(K_TIMEOUT_ABS_US(due + vg_plan.base_us));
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
    bool f10_open = false;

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
        if (due >= MS(VG_F10_START_MS) && due < MS(VG_F10_END_MS)) {
            uint64_t into = (due - MS(VG_F10_START_MS)) % MS(VG_F10_PERIOD_MS);

            next_tx = into == 0u ? due + MS(10) : due + MS(VG_F10_PERIOD_MS - 10u);
            if (next_tx >= MS(VG_F10_END_MS)) {
                next_tx = (next_tx + MS(10) - 1u) / MS(10) * MS(10); /* back on the 10 ms grid */
            }
        }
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
            f10_open = true;
            log_line("FAULT t=%llu id=F10 phase=start", (unsigned long long)now_us());
        }
        if (f10_open && t_ms >= VG_F10_END_MS) {
            f10_open = false;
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
        if (t_ms >= VG_F14_START_MS && t_ms < VG_F14_END_MS) {
            speed = vg_plan.f14_speed_x100;
        }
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
    if (t_ms == VG_F12_START_MS) {
        log_line("FAULT t=%llu id=F12 phase=start", (unsigned long long)now_us());
    }
    if (t_ms == VG_F12_END_MS) {
        log_line("FAULT t=%llu id=F12 phase=end", (unsigned long long)now_us());
    }
    if (vg_pack_110(data, &m) == 0) {
        bool f12 = t_ms >= VG_F12_START_MS && t_ms < VG_F12_END_MS;

        if (f12 && t_ms < VG_F12_BAD_CRC_END_MS) {
            data[7] ^= 0xFFu;
        }
        tx_frame_dlc(VG_MSG_ABS_WHEELS_ID, data,
                     f12 && t_ms >= VG_F12_BAD_CRC_END_MS ? 7u : VG_FRAME_DLC);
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
    if (t_ms == VG_F13_START_MS) {
        log_line("FAULT t=%llu id=F13 phase=start", (unsigned long long)now_us());
    }
    if (t_ms == VG_F13_END_MS) {
        log_line("FAULT t=%llu id=F13 phase=end", (unsigned long long)now_us());
    }
    /* The F13 frames and the good frame after them carry the same counter: they are all dropped. */
    if (!f8 && !(t_ms > VG_F13_START_MS && t_ms <= VG_F13_END_MS)) {
        *counter = (uint8_t)((*counter + (t_ms + 20u == VG_F6_START_MS ? 3u : 1u)) & 0x0Fu);
    }
    if (t_ms >= VG_F13_START_MS && t_ms < VG_F13_END_MS) {
        vg_130_t bad = {.counter = *counter, .brake_fault = 1u, .abs_active = 0u};

        if (vg_pack_130(data, &bad) == 0) {
            for (unsigned int b = 0; b < 256u; b++) {
                data[6] = (uint8_t)b;
                if (vg_e2e_crc8(VG_MSG_ABS_STATUS_DATA_ID, data) == 0u) {
                    break;
                }
            }
            data[7] = 0u;
            tx_frame_dlc(VG_MSG_ABS_STATUS_ID, data, 7u);
        }
        return;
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
    uint16_t packv = vg_plan.packv_x10;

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
        if (t_ms >= VG_SOC10_START_MS) {
            soc = 20u; /* exactly 10.0 %: BattLow stays 0 */
        }
        if (t_ms >= VG_HALF_START_MS && t_ms < VG_HALF_END_MS) {
            packv = VG_HALF_PACKV_X10;
            packi = vg_plan.half_packi_x10;
        }
    }
    if (f7) {
        soc = VG_F7_SOC_X2;
    }
    if (t_ms == VG_F14_START_MS) {
        log_line("FAULT t=%llu id=F14 phase=start", (unsigned long long)now_us());
    }
    if (t_ms == VG_F14_END_MS) {
        log_line("FAULT t=%llu id=F14 phase=end", (unsigned long long)now_us());
    }
    if (t_ms >= VG_F14_START_MS && t_ms < VG_F14_END_MS) {
        soc = VG_F14_SOC_X2;
        packi = t_ms < VG_F14_SIGN_MS ? vg_plan.f14_packi_x10 : (int16_t)-vg_plan.f14_packi_x10;
    }
    vg_1a0_t m = {.counter = *counter, .soc_x2 = soc, .packv_x10 = packv,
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

/* The flow control the tester answers a first frame with, and how long it waits before that. */
struct fc_plan {
    uint8_t block_size;
    uint8_t stmin; /* as on the bus: 00 to 7F ms, F1 to F9 100 us each */
    uint32_t delay_ms;
    bool wait;     /* first a flow control with status WAIT */
    bool overflow; /* status OVERFLOW: the gateway has to give up */
};

static unsigned silent_requests;

static int send_fc_frame(const uint8_t fc[8], uint32_t delay_ms)
{
    if (delay_ms > 0u) {
        k_sleep(K_MSEC(delay_ms));
    }
    return uds_send(fc);
}

/* One request (always a single frame) and its response (single or multi-frame). The frames go
 * to the log as they are; the checks read those, not the result returned here. */
static int uds_request(const uint8_t *req, uint16_t req_len, uint8_t *resp, uint16_t *resp_len,
                       const struct fc_plan *fc_plan)
{
    uint8_t frame[8] = {0};
    uint8_t assembled[128];
    uint8_t fc[8];
    struct uds_rx_msg rx;
    vg_isotp_rx_t isotp_rx;
    bool send_fc = false;
    int r;

    *resp_len = 0u;
    if (req_len > 7u) {
        return -1;
    }
    while (k_msgq_get(&uds_rx_q, &rx, K_NO_WAIT) == 0) {
        uds_log_rx(rx.data, rx.t_us); /* late or unasked frames of the previous exchange */
    }
    frame[0] = (uint8_t)req_len;
    memcpy(&frame[1], req, req_len);
    if (uds_send(frame) != 0) {
        return -2;
    }
    vg_isotp_rx_init(&isotp_rx, assembled, sizeof(assembled));
    /* A gateway that answers nothing must not push the session past the end of the shift. */
    if (uds_wait_rx(&rx, silent_requests >= 3u ? 60u : 200u) != 0) {
        silent_requests++;
        return -3;
    }
    silent_requests = 0u;
    for (;;) {
        uds_log_rx(rx.data, rx.t_us);
        r = vg_isotp_rx_feed(&isotp_rx, rx.dlc, rx.data, fc_plan->block_size, fc_plan->stmin,
                             &send_fc, fc);
        if (send_fc && (fc_plan->wait || fc_plan->overflow)) {
            uint8_t other[8] = {fc_plan->wait ? 0x31u : 0x32u};

            if (send_fc_frame(other, fc_plan->delay_ms) != 0) {
                return -2;
            }
            if (fc_plan->overflow) {
                while (uds_wait_rx(&rx, 60u) == 0) {
                    uds_log_rx(rx.data, rx.t_us); /* nothing may come any more */
                }
                return -5;
            }
        }
        if (send_fc && send_fc_frame(fc, fc_plan->delay_ms) != 0) {
            return -2;
        }
        if (r != 0) {
            break;
        }
        if (uds_wait_rx(&rx, 200u) != 0) {
            return -3;
        }
    }
    if (r < 0) {
        return -4;
    }
    memcpy(resp, assembled, isotp_rx.total);
    *resp_len = isotp_rx.total;
    return 0;
}

/* Send a request, log a line for the report, leave 20 ms. Returns the uds_request result. */
static int step(const char *name, const uint8_t *req, uint16_t req_len, uint8_t *resp,
                uint16_t *resp_len, const struct fc_plan *fc_plan)
{
    int rc = uds_request(req, req_len, resp, resp_len, fc_plan);

    if (rc != 0) {
        log_line("UDS_STEP t=%llu step=%s result=none rc=%d", (unsigned long long)now_us(), name, rc);
    } else if (*resp_len >= 3u && resp[0] == 0x7Fu) {
        log_line("UDS_STEP t=%llu step=%s result=nrc_%02x", (unsigned long long)now_us(), name,
                 (unsigned)resp[2]);
    } else {
        log_line("UDS_STEP t=%llu step=%s result=positive len=%u", (unsigned long long)now_us(),
                 name, (unsigned)*resp_len);
    }
    k_sleep(K_MSEC(20));
    return rc;
}

#define STEP(name, plan, ...)                                                          \
    do {                                                                               \
        const uint8_t req_[] = {__VA_ARGS__};                                          \
        last_request_t = now_us();                                                     \
        (void)step(name, req_, sizeof(req_), resp, &resp_len, plan);                   \
    } while (0)

/* Ask for a seed and answer it with key ^ wrong. */
static void unlock(const char *name, uint32_t wrong, const struct fc_plan *plan)
{
    const uint8_t seed_req[] = {0x27u, 0x01u};
    uint8_t resp[128];
    uint16_t resp_len;
    uint32_t seed, key;

    if (step("seed", seed_req, sizeof(seed_req), resp, &resp_len, plan) != 0 || resp_len != 6u ||
        resp[0] != 0x67u || resp[1] != 0x01u) {
        return;
    }
    seed = ((uint32_t)resp[2] << 24) | ((uint32_t)resp[3] << 16) | ((uint32_t)resp[4] << 8) | resp[5];
    key = gw_seedkey_compute(seed) ^ wrong;
    {
        const uint8_t key_req[] = {0x27u, 0x02u, (uint8_t)(key >> 24), (uint8_t)(key >> 16),
                                   (uint8_t)(key >> 8), (uint8_t)key};

        (void)step(name, key_req, sizeof(key_req), resp, &resp_len, plan);
    }
}

static uint32_t extra_writes;

/* A write whose answer depends on the state of the server, at about half of the places. */
static void maybe_write(const struct fc_plan *plan)
{
    const uint8_t req[] = {0x2Eu, 0xD0u, 0x10u, 0x00u, 0x05u};
    uint8_t resp[128];
    uint16_t resp_len;

    if ((extra_writes & 1u) != 0u) {
        (void)step("write_extra", req, sizeof(req), resp, &resp_len, plan);
    }
    extra_writes >>= 1;
}

/* Up to two wrong keys, then the right one. */
static void unlock_round(uint8_t wrong_keys, const struct fc_plan *plan)
{
    for (uint8_t i = 0u; i < wrong_keys; i++) {
        unlock("wrong_key", vg_plan.wrong_key_xor[i], plan);
        maybe_write(plan);
    }
    unlock("right_key", 0u, plan);
    maybe_write(plan);
}

/* Level 1: single frames. Level 2: also multi-frame reads. Level 3: also security and S3.
 * The twin repeats this order (twin/host_twin.py, run). */
static void run_tester(void)
{
    const struct fc_plan plain = {.block_size = 0u, .stmin = 5u, .delay_ms = 0u};
    const struct fc_plan drawn = {.block_size = vg_plan.fc_block_size,
                                  .stmin = vg_plan.fc_stmin_ms,
                                  .delay_ms = vg_plan.fc_delay_ms};
    const struct fc_plan wait = {.block_size = 0u, .stmin = vg_plan.fc_stmin_us,
                                 .delay_ms = vg_plan.fc_delay_ms, .wait = true};
    const struct fc_plan overflow = {.delay_ms = vg_plan.fc_delay_ms, .overflow = true};
    uint8_t resp[128];
    uint16_t resp_len;
    uint64_t last_request_t = 0u;
    uint64_t locked_t;

    extra_writes = vg_plan.extra_writes;
    wait_until(MS(VG_TESTER_START_MS));
    if (node_level >= 3u) {
        STEP("write_default_session", &plain, 0x2Eu, 0xD0u, 0x10u, 0x00u, 0x05u);
    }
    STEP("session_extended", &plain, 0x10u, 0x03u);
    if (node_level >= 2u) {
        STEP("read_vin", &plain, 0x22u, 0xF1u, 0x90u);
    }
    STEP("read_f195", &plain, 0x22u, 0xF1u, 0x95u);
    STEP("read_unknown_did", &plain, 0x22u, 0x12u, 0x34u);
    if (node_level >= 3u) {
        STEP("read_short", &plain, 0x22u, 0xF1u);
        STEP("session_unknown", &plain, 0x10u, 0x04u);
        STEP("unknown_service", &plain, 0x14u, 0xFFu, 0xFFu, 0xFFu);
        STEP("write_locked", &plain, 0x2Eu, 0xD0u, 0x10u, 0x00u, 0x05u);
        for (int i = 0; i < 3; i++) {
            unlock_round(vg_plan.wrong_keys[i], &plain);
            STEP("session_again", &plain, 0x10u, 0x03u);
            maybe_write(&plain);
        }
        for (int i = 0; i < 3; i++) {
            unlock("wrong_key", vg_plan.wrong_key_xor[i], &plain);
        }
        locked_t = now_us(); /* at least 20 ms after the third wrong key */
        STEP("seed_at_lockout_start", &plain, 0x27u, 0x01u);
        wait_until(locked_t + MS(1800));
        STEP("seed_before_lockout_end", &plain, 0x27u, 0x01u);
        wait_until(locked_t + MS(2150));
        unlock_round(vg_plan.wrong_keys[3], &plain);
        STEP("write_unknown_did", &plain, 0x2Eu, 0xD0u, 0x11u, 0x00u, 0x05u);
        STEP("write_short", &plain, 0x2Eu, 0xD0u, 0x10u, 0x00u);
        STEP("write_unlocked", &plain, 0x2Eu, 0xD0u, 0x10u, 0x00u, 0x05u);
    }
    if (node_level >= 2u) {
        STEP("read_d001", &drawn, 0x22u, 0xD0u, 0x01u);
        STEP("read_d002_wait", &wait, 0x22u, 0xD0u, 0x02u); /* 16 consecutive frames: 1 to 15, then 0 */
        STEP("read_d001_overflow", &overflow, 0x22u, 0xD0u, 0x01u);
    }
    if (node_level >= 3u) {
        /* 4.9 s of silence keep the session, 5.1 s end it (S3 = 5 s); a new session is locked. */
        for (int i = 0; i < 2; i++) {
            bool ends = (i == 0) == (vg_plan.s3_first != 0u);

            wait_until(last_request_t + (ends ? MS(5100) : MS(4900)));
            STEP(ends ? "write_after_s3" : "write_before_s3", &plain, 0x2Eu, 0xD0u, 0x10u, 0x00u, 0x06u);
            if (ends) {
                STEP("session_again", &plain, 0x10u, 0x03u);
                STEP("write_new_session", &plain, 0x2Eu, 0xD0u, 0x10u, 0x00u, 0x08u);
                if (i == 0) {
                    unlock("right_key", 0u, &plain);
                    STEP("write_unlocked", &plain, 0x2Eu, 0xD0u, 0x10u, 0x00u, 0x05u);
                }
            }
        }
    }
    if (node_level >= 2u) {
        /* Again after F6 to F13: only now have 0x130 and 0x1A0 frames been dropped. */
        wait_until(MS(28000));
        STEP("read_d001_again", &drawn, 0x22u, 0xD0u, 0x01u);
    }
}

/* n4 sends nothing on a timer; this line shows that it ran to the end (labkit.completion). */
static void alive_tick(struct k_timer *timer)
{
    ARG_UNUSED(timer);
    log_line("ALIVE t=%llu", (unsigned long long)now_us());
}
K_TIMER_DEFINE(alive_timer, alive_tick, NULL);

static void run_dongle(void)
{
    struct vg_f3_fake fake;
    uint8_t c101 = 0u, c130 = 0u;
    uint64_t next_f3 = MS(VG_F3_START_MS);
    bool started = false;

    k_timer_start(&alive_timer, K_MSEC(500), K_MSEC(500));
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
    vg_plan_init(run_seed);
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