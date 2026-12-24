#include "vg_can.h"

#include <stdint.h>

#include <zephyr/device.h>
#include <zephyr/irq.h>
#include <zephyr/kernel.h>
#include <zephyr/sys/sys_io.h>

#include "vangate_dbc.h"

#define CAN1_FMR 0x200u
#define CAN1_FA1R 0x21Cu
#define CAN1_FFA1R 0x214u
#define CAN1_F0R1 0x240u
#define CAN1_RF1R 0x010u
#define CAN1_RI1R 0x1C0u
#define CAN1_RDT1R 0x1C4u
#define CAN1_RL1R 0x1C8u
#define CAN1_RH1R 0x1CCu

static const struct device *const can_pt = DEVICE_DT_GET(DT_NODELABEL(can1));
static const struct device *const can_body = DEVICE_DT_GET(DT_NODELABEL(can2));
static vg_can_rx_cb_t pt_cb;
static vg_can_rx_cb_t body_cb;
static void *cb_user;

/*
 * STM32 bxCAN has two 3-deep receive FIFOs; the stock Zephyr driver routes every filter
 * to FIFO 0.  The powertrain side receives four frames in one slot (0x101, 0x110, 0x130,
 * 0x1A0 at every 200 ms tick), so all powertrain ids are placed in two raw 16-bit filter
 * banks (11 and 12) routed to RX FIFO 1 and served by our own RX1 interrupt.  The body bus
 * uses the Zephyr driver's all-mask filter on RX FIFO 0.  This keeps the two FIFOs apart
 * (vg03-burst8).
 */
static uint32_t raw_filter_word(uint32_t id, uint32_t sub)
{
    uint32_t stid = id << 5; /* IDE = 0, RTR = 0 for a data frame */
    uint32_t mask = (0x7FFu << 5) | (1u << 4) | (1u << 3);

    (void)sub;
    return stid | (mask << 16);
}

static void raw_pt_isr(const void *arg)
{
    uintptr_t base = (uintptr_t)DT_REG_ADDR(DT_NODELABEL(can1));

    ARG_UNUSED(arg);
    while (sys_read32(base + CAN1_RF1R) & 0x03u) {
        uint32_t rir = sys_read32(base + CAN1_RI1R);
        uint32_t rdtr = sys_read32(base + CAN1_RDT1R);
        uint32_t rlr = sys_read32(base + CAN1_RL1R);
        uint32_t rhr = sys_read32(base + CAN1_RH1R);
        struct can_frame frame = {0};

        frame.id = (rir >> 21) & 0x7FFu;
        frame.dlc = (uint8_t)(rdtr & 0x0Fu);
        if (frame.dlc > 8u) {
            frame.dlc = 8u;
        }
        for (uint8_t i = 0; i < 4u; i++) {
            frame.data[i] = (uint8_t)((rlr >> (8u * i)) & 0xFFu);
            frame.data[4u + i] = (uint8_t)((rhr >> (8u * i)) & 0xFFu);
        }
        sys_write32(1u << 5, base + CAN1_RF1R); /* RFOM: release the FIFO 1 output mailbox */
        if (pt_cb) {
            pt_cb(&frame, cb_user);
        }
    }
}

static void setup_pt_fifo1(void)
{
    uintptr_t base = (uintptr_t)DT_REG_ADDR(DT_NODELABEL(can1));
    uint32_t bank11 = 11u;
    uint32_t bank12 = 12u;
    uint32_t ffa = sys_read32(base + CAN1_FFA1R) | (1u << bank11) | (1u << bank12);
    uint32_t fa = sys_read32(base + CAN1_FA1R) | (1u << bank11) | (1u << bank12);

    sys_write32(sys_read32(base + CAN1_FMR) | 1u, base + CAN1_FMR); /* FINIT */
    sys_write32(raw_filter_word(VG_MSG_VCU_SPEED_ID, 0u),
                 base + CAN1_F0R1 + bank11 * 8u);
    sys_write32(raw_filter_word(VG_MSG_ABS_WHEELS_ID, 1u),
                 base + CAN1_F0R1 + bank11 * 8u + 4u);
    sys_write32(raw_filter_word(VG_MSG_ABS_STATUS_ID, 0u),
                 base + CAN1_F0R1 + bank12 * 8u);
    sys_write32(raw_filter_word(VG_MSG_BMS_STATUS_ID, 1u),
                 base + CAN1_F0R1 + bank12 * 8u + 4u);
    sys_write32(ffa, base + CAN1_FFA1R);
    sys_write32(fa, base + CAN1_FA1R);
    sys_write32(sys_read32(base + CAN1_FMR) & ~1u, base + CAN1_FMR);
}

static void z_on_body(const struct device *dev, struct can_frame *frame, void *user_data)
{
    ARG_UNUSED(dev);
    ARG_UNUSED(user_data);
    if (body_cb) {
        body_cb(frame, cb_user);
    }
}

int vg_can_start(vg_can_rx_cb_t on_pt, vg_can_rx_cb_t on_body, void *user_data)
{
    const struct can_filter all = {.id = 0u, .mask = 0u, .flags = 0u};
    int rc;

    pt_cb = on_pt;
    body_cb = on_body;
    cb_user = user_data;
    rc = can_set_mode(can_body, CAN_MODE_NORMAL);
    if (rc != 0) {
        return rc;
    }
    rc = can_add_rx_filter(can_body, z_on_body, NULL, &all);
    if (rc < 0) {
        return rc;
    }
    rc = can_start(can_body);
    if (rc != 0) {
        return rc;
    }
    rc = can_set_mode(can_pt, CAN_MODE_NORMAL);
    if (rc != 0) {
        return rc;
    }
    rc = can_start(can_pt);
    if (rc != 0) {
        return rc;
    }
    setup_pt_fifo1();
    IRQ_CONNECT(DT_IRQ_BY_NAME(DT_NODELABEL(can1), rx1, irq), 0, raw_pt_isr, NULL, 0);
    irq_enable(DT_IRQ_BY_NAME(DT_NODELABEL(can1), rx1, irq));
    return 0;
}
