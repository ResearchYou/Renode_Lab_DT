/* Trusted host suite for the VanGate gateway interface (firmware/include).
 * Compiled against the participant's sources at the image's level:
 *   level 1: packing, CRC/counter validation, 0x101 timeout rule
 *   level 2: also ISO-TP reassembly/segmentation and the UDS state machine
 * Prints PASS/FAIL lines and SUMMARY pass=N fail=M. */
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include "gw_cluster.h"
#include "gw_doors.h"
#include "gw_e2e.h"
#include "gw_seedkey.h"
#include "gw_uds.h"
#include "vangate_dbc.h"
#include "vg_codec.h"
#include "vg_isotp.h"

#ifndef VG_LEVEL
#define VG_LEVEL 2
#endif

static int passed, failed;

#define CHECK(cond)                                                        \
    do {                                                                   \
        if (!(cond)) {                                                     \
            printf("FAIL %s line %d: %s\n", __func__, __LINE__, #cond);    \
            failed++;                                                      \
            return;                                                        \
        }                                                                  \
    } while (0)

#define CHECK_EQ_INT(actual, expect)                                                   \
    do {                                                                               \
        long long a_ = (long long)(actual), e_ = (long long)(expect);                  \
        if (a_ != e_) {                                                                \
            printf("FAIL %s line %d: %s = %lld, expected %lld\n", __func__, __LINE__,  \
                   #actual, a_, e_);                                                   \
            failed++;                                                                  \
            return;                                                                    \
        }                                                                              \
    } while (0)

#define RUN(fn)                                                            \
    do {                                                                   \
        int before = failed;                                               \
        fn();                                                              \
        if (failed == before) {                                            \
            printf("PASS %s\n", #fn);                                      \
            passed++;                                                      \
        }                                                                  \
    } while (0)

static gw_e2e_result_t feed_101(gw_e2e_t *state, uint8_t counter, uint8_t dlc, bool bad_crc)
{
    uint8_t data[8];
    vg_101_t m = {.counter = counter, .veh_speed_x100 = 2500u, .gear = 1u,
                  .ready_to_drive = 1u};

    if (vg_pack_101(data, &m) != 0) {
        return GW_E2E_DROP_DLC;
    }
    if (bad_crc) {
        data[7] ^= 0xFFu;
    }
    return gw_e2e_validate(state, dlc, VG_MSG_VCU_SPEED_DATA_ID, data);
}

static void test_crc_and_counter(void)
{
    const uint8_t check[] = "123456789";
    gw_e2e_t s;

    CHECK_EQ_INT(vg_crc8_j1850(check, 9), 0x4Bu);
    CHECK(vg_e2e_crc8(VG_MSG_VCU_SPEED_DATA_ID, (const uint8_t[8]){0x12}) !=
          vg_e2e_crc8(VG_MSG_BMS_STATUS_DATA_ID, (const uint8_t[8]){0x12}));
    gw_e2e_init(&s);
    CHECK_EQ_INT(feed_101(&s, 1u, 8u, false), GW_E2E_OK);
    CHECK(s.ref_valid);
    CHECK_EQ_INT(s.ref_counter, 1u);
    CHECK_EQ_INT(feed_101(&s, 2u, 7u, false), GW_E2E_DROP_DLC);
    CHECK_EQ_INT(s.drop_dlc, 1u);
    CHECK_EQ_INT(feed_101(&s, 2u, 8u, true), GW_E2E_DROP_CRC);
    CHECK_EQ_INT(s.drop_crc, 1u);
    CHECK_EQ_INT(s.ref_counter, 1u);
    CHECK_EQ_INT(feed_101(&s, 2u, 8u, false), GW_E2E_OK);
    CHECK_EQ_INT(s.ref_counter, 2u);
    CHECK_EQ_INT(feed_101(&s, 4u, 8u, false), GW_E2E_OK);
    CHECK_EQ_INT(s.ref_counter, 4u);
    CHECK_EQ_INT(feed_101(&s, 4u, 8u, false), GW_E2E_DROP_COUNTER);
    CHECK_EQ_INT(s.drop_counter, 1u);
    CHECK_EQ_INT(s.ref_counter, 4u);
    CHECK_EQ_INT(feed_101(&s, 7u, 8u, false), GW_E2E_DROP_COUNTER);
    CHECK_EQ_INT(s.drop_counter, 2u);
    CHECK_EQ_INT(s.ref_counter, 7u);
    CHECK_EQ_INT(feed_101(&s, 8u, 8u, false), GW_E2E_OK);
    /* Wrap-around 14 -> 0 is a step of 2. */
    gw_e2e_reset(&s);
    CHECK_EQ_INT(feed_101(&s, 14u, 8u, false), GW_E2E_OK);
    CHECK_EQ_INT(feed_101(&s, 0u, 8u, false), GW_E2E_OK);
    CHECK_EQ_INT(feed_101(&s, 1u, 8u, false), GW_E2E_OK);
    gw_e2e_reset(&s);
    CHECK(!s.ref_valid);
    CHECK_EQ_INT(s.drop_counter, 2u);
    CHECK_EQ_INT(feed_101(&s, 9u, 8u, false), GW_E2E_OK);
    CHECK_EQ_INT(s.ref_counter, 9u);
}

static void test_packing(void)
{
    gw_doors_t d;
    uint8_t data[8];
    vg_210_t m;
    gw_cluster_t c;
    vg_300_t out;

    CHECK_EQ_INT(gw_disp_speed_raw(0u), 0);
    CHECK_EQ_INT(gw_disp_speed_raw(5u), 1);
    CHECK_EQ_INT(gw_disp_speed_raw(14u), 1);
    CHECK_EQ_INT(gw_disp_speed_raw(15u), 2);
    CHECK_EQ_INT(gw_disp_speed_raw(5005u), 501);
    CHECK_EQ_INT(gw_disp_speed_raw(65535u), 4095);
    CHECK_EQ_INT(gw_soc_pct(1u), 1);
    CHECK_EQ_INT(gw_soc_pct(19u), 10);
    CHECK_EQ_INT(gw_soc_pct(254u), 127);
    CHECK_EQ_INT(gw_batt_low_raw(19u), 1);
    CHECK_EQ_INT(gw_batt_low_raw(20u), 0);
    CHECK_EQ_INT(gw_pack_power_kw(3500, -1800), -63);
    CHECK_EQ_INT(gw_pack_power_kw(3500, 450), 16);
    CHECK_EQ_INT(gw_pack_power_kw(500, -1100), -6);
    CHECK_EQ_INT(gw_pack_power_kw(3500, 32767), 127);
    CHECK_EQ_INT(gw_pack_power_kw(3500, -32768), -127);

    gw_doors_init(&d);
    CHECK_EQ_INT(gw_doors_next_frame(&d, data), 0);
    CHECK(vg_unpack_210(data, &m));
    CHECK_EQ_INT(m.counter, 1);
    CHECK_EQ_INT(m.doors, 0);
    CHECK(gw_doors_set(&d, VG_DOOR_DRIVER | VG_DOOR_SLIDING));
    CHECK_EQ_INT(gw_doors_next_frame(&d, data), 0);
    CHECK(vg_unpack_210(data, &m));
    CHECK_EQ_INT(m.counter, 2);
    CHECK_EQ_INT(m.doors, VG_DOOR_DRIVER | VG_DOOR_SLIDING);

    gw_cluster_init(&c);
    gw_cluster_on_101(&c, 1000u, 5000u);
    gw_cluster_on_101(&c, 2000u, 5000u);
    gw_cluster_on_130(&c, 1u);
    gw_cluster_on_1a0(&c, 19u, 3500u, -1800);
    CHECK(!gw_cluster_build(&c, 3000u, &out));
    CHECK_EQ_INT(out.disp_speed_x10, 500);
    CHECK_EQ_INT(out.soc_pct, 10);
    CHECK_EQ_INT(out.batt_low, 1);
    CHECK_EQ_INT(out.brake_warn, 1);
    CHECK_EQ_INT(out.pack_power_kw, -63);
    CHECK_EQ_INT(out.speed_valid, 1);
    {
        uint8_t frame[8];
        vg_300_t back;

        out.counter = 3u;
        CHECK_EQ_INT(vg_pack_300(frame, &out), 0);
        CHECK(vg_unpack_300(frame, &back));
        CHECK_EQ_INT(back.disp_speed_x10, 500);
        CHECK_EQ_INT(back.pack_power_kw, -63);
    }
}

static void test_timeout_rule(void)
{
    gw_cluster_t c;
    vg_300_t m;
    uint64_t t;

    gw_cluster_init(&c);
    CHECK(gw_cluster_build(&c, 0u, &m));
    CHECK_EQ_INT(m.speed_valid, 0);
    CHECK_EQ_INT(m.disp_speed_x10, 0);
    CHECK_EQ_INT(m.batt_low, 1);
    gw_cluster_on_101(&c, 1000u, 5000u);
    CHECK(!gw_cluster_build(&c, 2000u, &m));
    CHECK_EQ_INT(m.speed_valid, 0);
    gw_cluster_on_101(&c, 2000u, 5000u);
    CHECK(!gw_cluster_build(&c, 3000u, &m));
    CHECK_EQ_INT(m.speed_valid, 1);
    CHECK_EQ_INT(m.disp_speed_x10, 500);
    gw_cluster_on_130(&c, 1u);
    gw_cluster_on_1a0(&c, 19u, 3500u, -1800);
    CHECK(!gw_cluster_build(&c, 2000u + 30000u, &m));
    CHECK_EQ_INT(m.speed_valid, 1);
    CHECK(gw_cluster_build(&c, 2000u + 30001u, &m));
    CHECK_EQ_INT(m.speed_valid, 0);
    CHECK_EQ_INT(m.soc_pct, 10);
    CHECK_EQ_INT(m.brake_warn, 1);

    t = 50000u;
    gw_cluster_on_101(&c, t, 1000u);
    CHECK(!gw_cluster_build(&c, t + 1000u, &m));
    CHECK_EQ_INT(m.speed_valid, 0);
    gw_cluster_on_101_invalid(&c);
    gw_cluster_on_101(&c, t + 10000u, 1000u);
    CHECK(!gw_cluster_build(&c, t + 11000u, &m));
    CHECK_EQ_INT(m.speed_valid, 0);
    gw_cluster_on_101(&c, t + 20000u, 1000u);
    CHECK(!gw_cluster_build(&c, t + 21000u, &m));
    CHECK_EQ_INT(m.speed_valid, 1);
    CHECK_EQ_INT(m.disp_speed_x10, 100);

    /* A timeout between two valid frames resets the recovery count. */
    gw_cluster_init(&c);
    gw_cluster_on_101(&c, 1000u, 2000u);
    gw_cluster_on_101(&c, 2000u, 2000u);
    CHECK(!gw_cluster_build(&c, 3000u, &m));
    CHECK_EQ_INT(m.speed_valid, 1);
    CHECK(gw_cluster_tick(&c, 50000u));
    gw_cluster_on_101(&c, 50000u, 2000u);
    CHECK(!gw_cluster_build(&c, 51000u, &m));
    CHECK_EQ_INT(m.speed_valid, 0);
    CHECK(gw_cluster_tick(&c, 90000u));
    gw_cluster_on_101(&c, 90000u, 2000u);
    CHECK(!gw_cluster_build(&c, 91000u, &m));
    CHECK_EQ_INT(m.speed_valid, 0);
    CHECK(!gw_cluster_tick(&c, 100000u));
    gw_cluster_on_101(&c, 100000u, 2000u);
    CHECK(!gw_cluster_build(&c, 101000u, &m));
    CHECK_EQ_INT(m.speed_valid, 1);
}

#if VG_LEVEL >= 2
static void test_isotp_reassembly(void)
{
    const uint8_t sf[] = {0x05, 0x31, 0x32, 0x33, 0x34, 0x35, 0, 0};
    const uint8_t ff[] = {0x10, 0x14, 0x62, 0xF1, 0x90, 0x57, 0x47, 0x41};
    const uint8_t cf1[] = {0x21, 0x54, 0x45, 0x56, 0x41, 0x4E, 0x30, 0x30};
    const uint8_t cf2[] = {0x22, 0x30, 0x30, 0x30, 0x30, 0x30, 0x30, 0x31};
    const uint8_t payload[] = {0x62, 0xF1, 0x90, 'W', 'G', 'A', 'T', 'E', 'V', 'A',
                               'N', '0', '0', '0', '0', '0', '0', '0', '0', '1'};
    uint8_t buf[32], fc[8];
    vg_isotp_rx_t rx;
    vg_isotp_tx_t tx;
    uint8_t f[8], dlc;
    bool send_fc = false;
    int r;

    vg_isotp_rx_init(&rx, buf, sizeof(buf));
    r = vg_isotp_rx_feed(&rx, 8, sf, 0, 5, &send_fc, fc);
    CHECK_EQ_INT(r, 1);
    CHECK(!send_fc);
    CHECK_EQ_INT(rx.total, 5);
    CHECK(memcmp(buf, "12345", 5) == 0);

    vg_isotp_rx_init(&rx, buf, sizeof(buf));
    r = vg_isotp_rx_feed(&rx, 8, ff, 0, 5, &send_fc, fc);
    CHECK_EQ_INT(r, 0);
    CHECK(send_fc);
    CHECK_EQ_INT(fc[0], 0x30);
    CHECK_EQ_INT(fc[1], 0);
    CHECK_EQ_INT(fc[2], 5);
    r = vg_isotp_rx_feed(&rx, 8, cf1, 0, 5, &send_fc, fc);
    CHECK_EQ_INT(r, 0);
    r = vg_isotp_rx_feed(&rx, 8, cf2, 0, 5, &send_fc, fc);
    CHECK_EQ_INT(r, 1);
    CHECK_EQ_INT(rx.total, 20);
    CHECK(memcmp(buf, payload, 20) == 0);

    vg_isotp_rx_init(&rx, buf, sizeof(buf));
    CHECK_EQ_INT(vg_isotp_rx_feed(&rx, 8, ff, 0, 5, &send_fc, fc), 0);
    CHECK_EQ_INT(vg_isotp_rx_feed(&rx, 8, cf2, 0, 5, &send_fc, fc), -1);

    vg_isotp_tx_init(&tx, payload, sizeof(payload));
    CHECK_EQ_INT(vg_isotp_tx_next(&tx, f, &dlc), 1);
    CHECK(memcmp(f, ff, 8) == 0);
    CHECK(vg_isotp_tx_waiting_fc(&tx));
    {
        const uint8_t fc_in[8] = {0x30, 0x00, 0x05, 0, 0, 0, 0, 0};
        CHECK_EQ_INT(vg_isotp_tx_fc(&tx, fc_in), 1);
    }
    CHECK_EQ_INT(vg_isotp_tx_next(&tx, f, &dlc), 1);
    CHECK(memcmp(f, cf1, 8) == 0);
    CHECK_EQ_INT(vg_isotp_tx_next(&tx, f, &dlc), 1);
    CHECK(memcmp(f, cf2, 8) == 0);
    CHECK(vg_isotp_tx_done(&tx));
    CHECK_EQ_INT(vg_isotp_stmin_us(5), 5000);
    CHECK_EQ_INT(vg_isotp_stmin_us(0xF5), 500);
}

static uint16_t uds_req(gw_uds_t *uds, uint64_t t, const uint8_t *data, uint16_t len,
                        uint8_t *resp, const uint32_t drops[12])
{
    uint16_t resp_len = 0;

    (void)gw_uds_handle(uds, t, data, len, drops, resp, 128, &resp_len);
    return resp_len;
}

static void test_uds_state_machine(void)
{
    gw_uds_t uds;
    uint8_t resp[128];
    uint16_t len;
    const uint32_t drops[12] = {1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12};
    const uint8_t r10_3[] = {0x10, 0x03};
    const uint8_t r10_1[] = {0x10, 0x01};
    const uint8_t rvin[] = {0x22, 0xF1, 0x90};
    const uint8_t rsw[] = {0x22, 0xF1, 0x95};
    const uint8_t rdrops[] = {0x22, 0xD0, 0x01};
    const uint8_t rbad[] = {0x22, 0x12, 0x34};
    const uint8_t rseed[] = {0x27, 0x01};
    const uint8_t rlocked[] = {0x2E, 0xD0, 0x10, 0x00, 0x05};
    const uint8_t runknown[] = {0x99};
    uint8_t rkey[6] = {0x27, 0x02, 0, 0, 0, 0};
    uint32_t seed;

    gw_uds_init(&uds, 1u);
    len = uds_req(&uds, 900000u, rlocked, 5, resp, drops);
    CHECK_EQ_INT(resp[2], GW_UDS_NRC_SERVICE_NOT_SUPPORTED_IN_SESSION);
    len = uds_req(&uds, 1000000u, r10_3, 2, resp, drops);
    CHECK_EQ_INT(len, 2);
    CHECK_EQ_INT(resp[0], 0x50);
    CHECK_EQ_INT(resp[1], 0x03);
    len = uds_req(&uds, 1010000u, rlocked, 5, resp, drops);
    CHECK_EQ_INT(resp[2], GW_UDS_NRC_SECURITY_ACCESS_DENIED);
    len = uds_req(&uds, 1020000u, rvin, 3, resp, drops);
    CHECK_EQ_INT(len, 20);
    CHECK_EQ_INT(resp[0], 0x62);
    CHECK(memcmp(&resp[3], GW_UDS_VIN, 17) == 0);
    len = uds_req(&uds, 1030000u, rsw, 3, resp, drops);
    CHECK_EQ_INT(len, 7);
    CHECK(memcmp(&resp[3], GW_UDS_SW_VERSION, 4) == 0);
    len = uds_req(&uds, 1040000u, rdrops, 3, resp, drops);
    CHECK_EQ_INT(len, 51);
    CHECK_EQ_INT(resp[6], 1);
    CHECK_EQ_INT(resp[50], 12);
    len = uds_req(&uds, 1050000u, rbad, 3, resp, drops);
    CHECK_EQ_INT(resp[2], GW_UDS_NRC_REQUEST_OUT_OF_RANGE);
    for (unsigned attempt = 0; attempt < 3u; attempt++) {
        len = uds_req(&uds, 1100000u + attempt * 100000u, rseed, 2, resp, drops);
        CHECK_EQ_INT(len, 6);
        CHECK_EQ_INT(resp[0], 0x67);
        CHECK_EQ_INT(resp[1], 0x01);
        seed = ((uint32_t)resp[2] << 24) | ((uint32_t)resp[3] << 16) |
               ((uint32_t)resp[4] << 8) | resp[5];
        {
            uint32_t wrong = gw_seedkey_compute(seed) ^ 0x1u;

            rkey[2] = (uint8_t)(wrong >> 24);
            rkey[3] = (uint8_t)(wrong >> 16);
            rkey[4] = (uint8_t)(wrong >> 8);
            rkey[5] = (uint8_t)wrong;
        }
        len = uds_req(&uds, 1150000u + attempt * 100000u, rkey, 6, resp, drops);
        CHECK_EQ_INT(resp[0], 0x7F);
        CHECK_EQ_INT(resp[2], attempt < 2u ? GW_UDS_NRC_INVALID_KEY
                                           : GW_UDS_NRC_EXCEEDED_ATTEMPTS);
    }
    len = uds_req(&uds, 1400000u, rseed, 2, resp, drops);
    CHECK_EQ_INT(resp[2], GW_UDS_NRC_DELAY_NOT_EXPIRED);
    len = uds_req(&uds, 3500000u, rseed, 2, resp, drops);
    CHECK_EQ_INT(len, 6);
    seed = ((uint32_t)resp[2] << 24) | ((uint32_t)resp[3] << 16) |
           ((uint32_t)resp[4] << 8) | resp[5];
    {
        uint32_t key = gw_seedkey_compute(seed);

        rkey[2] = (uint8_t)(key >> 24);
        rkey[3] = (uint8_t)(key >> 16);
        rkey[4] = (uint8_t)(key >> 8);
        rkey[5] = (uint8_t)key;
    }
    len = uds_req(&uds, 3510000u, rkey, 6, resp, drops);
    CHECK_EQ_INT(len, 2);
    CHECK_EQ_INT(resp[0], 0x67);
    CHECK_EQ_INT(resp[1], 0x02);
    len = uds_req(&uds, 3600000u, rlocked, 5, resp, drops);
    CHECK_EQ_INT(len, 3);
    CHECK_EQ_INT(resp[0], 0x6E);
    len = uds_req(&uds, 3620000u, (const uint8_t[]){0x2E, 0xD0}, 2, resp, drops);
    CHECK_EQ_INT(resp[2], GW_UDS_NRC_INCORRECT_LENGTH);
    len = uds_req(&uds, 3630000u, runknown, 1, resp, drops);
    CHECK_EQ_INT(resp[2], GW_UDS_NRC_SERVICE_NOT_SUPPORTED);
    len = uds_req(&uds, 3630000u + 5000001u, rlocked, 5, resp, drops);
    CHECK_EQ_INT(resp[2], GW_UDS_NRC_SERVICE_NOT_SUPPORTED_IN_SESSION);
    len = uds_req(&uds, 9000000u, (const uint8_t[]){0x10, 0x04}, 2, resp, drops);
    CHECK_EQ_INT(resp[2], GW_UDS_NRC_SUBFUNCTION_NOT_SUPPORTED);
    len = uds_req(&uds, 9010000u, (const uint8_t[]){0x10, 0x03, 0x00}, 3, resp, drops);
    CHECK_EQ_INT(resp[2], GW_UDS_NRC_INCORRECT_LENGTH);
    len = uds_req(&uds, 9020000u, r10_1, 2, resp, drops);
    CHECK_EQ_INT(len, 2);
    CHECK_EQ_INT(resp[1], 0x01);
}
#endif

int main(void)
{
    RUN(test_crc_and_counter);
    RUN(test_packing);
    RUN(test_timeout_rule);
#if VG_LEVEL >= 2
    RUN(test_isotp_reassembly);
    RUN(test_uds_state_machine);
#endif
    printf("VG_NATIVE pass=%d fail=%d level=%d\n", passed, failed, VG_LEVEL);
    printf("SUMMARY pass=%d fail=%d\n", passed, failed);
    return failed == 0 ? 0 : 1;
}
