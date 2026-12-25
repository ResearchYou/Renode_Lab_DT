/* Host twin: the gateway's modules (any tree) behind the calls main.c makes, and the shift plan
 * of the trusted nodes. Compiled as a shared library by host_twin.py, never into an image. */
#include <stdbool.h>
#include <stdint.h>
#include <string.h>

#include "gw_cluster.h"
#include "gw_doors.h"
#include "gw_e2e.h"
#include "gw_uds.h"
#include "shift.h"
#include "vangate_dbc.h"
#include "vg_codec.h"
#include "vg_isotp.h"

static gw_e2e_t e101, e110, e130, e1a0;
static gw_cluster_t cluster;
static gw_doors_t doors;
static gw_uds_t uds;
static vg_isotp_rx_t rx;
static vg_isotp_tx_t tx;
static uint8_t rx_buf[128], response[128];
static uint8_t counter_300;

void twin_init(uint32_t gateway_seed)
{
    gw_e2e_init(&e101);
    gw_e2e_init(&e110);
    gw_e2e_init(&e130);
    gw_e2e_init(&e1a0);
    gw_cluster_init(&cluster);
    gw_doors_init(&doors);
    gw_uds_init(&uds, gateway_seed);
    vg_isotp_rx_init(&rx, rx_buf, sizeof(rx_buf));
    counter_300 = 0u;
}

void twin_pt(uint64_t t, uint32_t id, uint8_t dlc, const uint8_t *data)
{
    if (id == VG_MSG_VCU_SPEED_ID) {
        if (gw_cluster_tick(&cluster, t)) {
            gw_e2e_reset(&e101);
        }
        if (gw_e2e_validate(&e101, dlc, VG_MSG_VCU_SPEED_DATA_ID, data) == GW_E2E_OK) {
            vg_101_t m;

            (void)vg_unpack_101(data, &m);
            gw_cluster_on_101(&cluster, t, m.veh_speed_x100);
        } else {
            gw_cluster_on_101_invalid(&cluster);
        }
    } else if (id == VG_MSG_ABS_WHEELS_ID) {
        (void)gw_e2e_validate(&e110, dlc, VG_MSG_ABS_WHEELS_DATA_ID, data);
    } else if (id == VG_MSG_ABS_STATUS_ID) {
        if (gw_e2e_validate(&e130, dlc, VG_MSG_ABS_STATUS_DATA_ID, data) == GW_E2E_OK) {
            vg_130_t m;

            (void)vg_unpack_130(data, &m);
            gw_cluster_on_130(&cluster, m.brake_fault);
        }
    } else if (id == VG_MSG_BMS_STATUS_ID) {
        if (gw_e2e_validate(&e1a0, dlc, VG_MSG_BMS_STATUS_DATA_ID, data) == GW_E2E_OK) {
            vg_1a0_t m;

            (void)vg_unpack_1a0(data, &m);
            gw_cluster_on_1a0(&cluster, m.soc_x2, m.packv_x10, m.packi_x10);
        }
    }
}

int twin_door(const uint8_t *data)
{
    vg_310_t in;

    (void)vg_unpack_310(data, &in);
    return gw_doors_set(&doors, in.doors);
}

int twin_210(uint8_t *data) { return gw_doors_next_frame(&doors, data); }

int twin_300(uint64_t t, uint8_t *data)
{
    vg_300_t m;

    if (gw_cluster_build(&cluster, t, &m)) {
        gw_e2e_reset(&e101);
    }
    counter_300 = (uint8_t)((counter_300 + 1u) & 0x0Fu);
    m.counter = counter_300;
    return vg_pack_300(data, &m);
}

/* One frame from the tester. 1: a response is ready for twin_tx_next. */
int twin_request(uint64_t t, const uint8_t *frame)
{
    const gw_e2e_t *all[4] = {&e101, &e110, &e130, &e1a0};
    uint32_t drops[12];
    bool send_fc = false;
    uint8_t fc[8];
    uint16_t len = 0u;

    if (vg_isotp_rx_feed(&rx, 8u, frame, 0u, 10u, &send_fc, fc) != 1) {
        return 0;
    }
    for (unsigned i = 0; i < 4u; i++) {
        drops[3u * i] = all[i]->drop_dlc;
        drops[3u * i + 1u] = all[i]->drop_crc;
        drops[3u * i + 2u] = all[i]->drop_counter;
    }
    if (!gw_uds_handle(&uds, t, rx.buf, rx.total, drops, response, sizeof(response), &len) || len == 0u) {
        return 0;
    }
    vg_isotp_tx_init(&tx, response, len);
    return 1;
}

int twin_tx_next(uint8_t *data)
{
    uint8_t dlc;

    return vg_isotp_tx_next(&tx, data, &dlc);
}
int twin_tx_fc(const uint8_t *data) { return vg_isotp_tx_fc(&tx, data); }
int twin_tx_waiting(void) { return vg_isotp_tx_waiting_fc(&tx); }
uint32_t twin_tx_gap_us(void) { return vg_isotp_stmin_us(tx.stmin); }

uint32_t twin_plan(int i)
{
    const uint32_t v[] = {
        vg_plan.base_us, VG_F1_START_MS, VG_F1_END_MS, VG_F2_START_MS, VG_F2_END_MS, VG_F3_START_MS,
        VG_F3_END_MS, VG_F6_START_MS, VG_F6_END_MS, VG_F7_START_MS, VG_F7_END_MS, VG_F8_START_MS,
        VG_F8_END_MS, VG_F9_START_MS, VG_F9_END_MS, VG_F10_START_MS, VG_F10_END_MS, VG_F11A_START_MS,
        VG_F11A_END_MS, VG_F11B_START_MS, VG_F11B_END_MS, VG_F12_START_MS, VG_F12_END_MS, VG_F13_START_MS, VG_F13_END_MS, VG_F5_MS,
        vg_plan.packv_x10, (uint32_t)(int32_t)vg_plan.half_packi_x10, vg_plan.wrong_key_xor[0],
        vg_plan.wrong_key_xor[1], vg_plan.wrong_key_xor[2], vg_plan.fc_block_size,
        vg_plan.fc_stmin_ms, vg_plan.fc_delay_ms, vg_plan.wrong_keys[0], vg_plan.wrong_keys[1],
        vg_plan.wrong_keys[2], vg_plan.wrong_keys[3], vg_plan.extra_writes, vg_plan.s3_first,
        VG_F14_START_MS, VG_F14_END_MS, vg_plan.f14_speed_x100, (uint32_t)(int32_t)vg_plan.f14_packi_x10, vg_plan.fc_stmin_us,
    };

    return i >= 0 && i < (int)(sizeof(v) / sizeof(v[0])) ? v[i] : 0xFFFFFFFFu;
}
