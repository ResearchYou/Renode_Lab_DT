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

#include "shift.h"
#include "vangate_dbc.h"
#include "vg_codec.h"

#define ROLE_ADDR 0x080FC000u
#define SEED_ADDR 0x080FC004u
#define ROLE_VCU 0u
#define ROLE_BMS_ABS 1u
#define ROLE_BODY 3u
#define ROLE_DONGLE 4u

#define MS(ms) ((uint64_t)(ms) * 1000u)
#define F3_FAKE_BRAKE 1u

static const struct device *const can = DEVICE_DT_GET(DT_NODELABEL(can1));
static uint8_t node_role;
static uint32_t run_seed;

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
}

static int can_start_node(void)
{
    const struct can_filter all = {.id = 0u, .mask = 0u, .flags = 0u};
    int rc;

    rc = can_set_mode(can, CAN_MODE_NORMAL);
    if (rc != 0) {
        return rc;
    }
    rc = can_add_rx_filter(can, can_rx, NULL, &all);
    if (rc < 0) {
        return rc;
    }
    return can_start(can);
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
            vg_101_t m = {.counter = counter, .veh_speed_x100 = speed, .gear = gear,
                          .ready_to_drive = rtd};
            counter = (uint8_t)((counter + 1u) & 0x0Fu);
            m.counter = counter;
            if (vg_pack_101(data, &m) == 0) {
                tx_frame(VG_MSG_VCU_SPEED_ID, data);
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
    for (;;) {
        k_sleep(K_SECONDS(1));
    }
}

int main(void)
{
    int rc;

    node_role = (uint8_t)(*(volatile const uint32_t *)ROLE_ADDR & 0xFFu);
    run_seed = *(volatile const uint32_t *)SEED_ADDR;
    rc = can_start_node();
    log_line("BOOT t=%llu role=%u seed=%u can_rc=%d", (unsigned long long)now_us(),
             (unsigned)node_role, (unsigned)run_seed, rc);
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