/* Host unit tests for the reference gateway pure modules: gw_e2e (R1), gw_cluster (R2/R3)
 * and gw_doors (R4).  Prints PASS/FAIL lines and SUMMARY pass=N fail=M. */
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include "gw_cluster.h"
#include "gw_doors.h"
#include "gw_e2e.h"
#include "vangate_dbc.h"
#include "vg_codec.h"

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
    vg_101_t m = {.counter = counter, .veh_speed_x100 = 2500u, .gear = 1u, .ready_to_drive = 1u};

    if (vg_pack_101(data, &m) != 0) {
        return GW_E2E_DROP_DLC;
    }
    if (bad_crc) {
        data[7] ^= 0xFFu;
    }
    return gw_e2e_validate(state, dlc, VG_MSG_VCU_SPEED_DATA_ID, data);
}

static void test_e2e_every_branch(void)
{
    gw_e2e_t s;

    gw_e2e_init(&s);
    CHECK_EQ_INT(feed_101(&s, 1u, 8u, false), GW_E2E_OK); /* first frame sets ref=1 */
    CHECK(s.ref_valid);
    CHECK_EQ_INT(s.ref_counter, 1u);
    CHECK_EQ_INT(feed_101(&s, 2u, 7u, false), GW_E2E_DROP_DLC);
    CHECK_EQ_INT(s.drop_dlc, 1u);
    CHECK_EQ_INT(feed_101(&s, 2u, 8u, true), GW_E2E_DROP_CRC);
    CHECK_EQ_INT(s.drop_crc, 1u);
    CHECK_EQ_INT(s.ref_counter, 1u); /* bad CRC did not move the reference */
    CHECK_EQ_INT(feed_101(&s, 2u, 8u, false), GW_E2E_OK); /* d=1 */
    CHECK_EQ_INT(s.ref_counter, 2u);
    CHECK_EQ_INT(feed_101(&s, 4u, 8u, false), GW_E2E_OK); /* d=2 */
    CHECK_EQ_INT(s.ref_counter, 4u);
    CHECK_EQ_INT(feed_101(&s, 4u, 8u, false), GW_E2E_DROP_COUNTER); /* d=0 repeated */
    CHECK_EQ_INT(s.drop_counter, 1u);
    CHECK_EQ_INT(s.ref_counter, 4u); /* repeated leaves reference unchanged */
    CHECK_EQ_INT(feed_101(&s, 7u, 8u, false), GW_E2E_DROP_COUNTER); /* d=3 jump */
    CHECK_EQ_INT(s.drop_counter, 2u);
    CHECK_EQ_INT(s.ref_counter, 7u); /* jump resynchronises reference */
    CHECK_EQ_INT(feed_101(&s, 8u, 8u, false), GW_E2E_OK);
    CHECK_EQ_INT(s.ref_counter, 8u);
    /* Wrap-around: ref 14, receive 0 -> d=2 accepted; receive 1 -> d=1 accepted. */
    gw_e2e_reset(&s);
    CHECK_EQ_INT(feed_101(&s, 14u, 8u, false), GW_E2E_OK);
    CHECK_EQ_INT(feed_101(&s, 0u, 8u, false), GW_E2E_OK);
    CHECK_EQ_INT(s.ref_counter, 0u);
    CHECK_EQ_INT(feed_101(&s, 1u, 8u, false), GW_E2E_OK);
    CHECK_EQ_INT(feed_101(&s, 0u, 8u, false), GW_E2E_DROP_COUNTER); /* d=15 jump */
    CHECK_EQ_INT(s.ref_counter, 0u); /* reference moved back to received 0 */
    CHECK_EQ_INT(feed_101(&s, 1u, 8u, false), GW_E2E_OK);
    /* First frame after an explicit timeout reset has no counter comparison. */
    gw_e2e_reset(&s);
    CHECK(!s.ref_valid);
    CHECK_EQ_INT(feed_101(&s, 9u, 8u, false), GW_E2E_OK);
    CHECK_EQ_INT(s.ref_counter, 9u);
    CHECK_EQ_INT(s.drop_dlc, 1u);
    CHECK_EQ_INT(s.drop_crc, 1u);
    CHECK_EQ_INT(s.drop_counter, 3u);
    /* Reset keeps the drop counters. */
    gw_e2e_reset(&s);
    CHECK_EQ_INT(s.drop_counter, 3u);
    CHECK_EQ_INT(gw_e2e_validate(NULL, 8u, VG_MSG_VCU_SPEED_DATA_ID, NULL), GW_E2E_DROP_DLC);
}

static void test_cluster_rounding_and_saturation(void)
{
    CHECK_EQ_INT(gw_disp_speed_raw(0u), 0);
    CHECK_EQ_INT(gw_disp_speed_raw(4u), 0);
    CHECK_EQ_INT(gw_disp_speed_raw(5u), 1);
    CHECK_EQ_INT(gw_disp_speed_raw(14u), 1);
    CHECK_EQ_INT(gw_disp_speed_raw(15u), 2);
    CHECK_EQ_INT(gw_disp_speed_raw(5000u), 500);
    CHECK_EQ_INT(gw_disp_speed_raw(5004u), 500);
    CHECK_EQ_INT(gw_disp_speed_raw(5005u), 501);
    CHECK_EQ_INT(gw_disp_speed_raw(65535u), 4095);

    CHECK_EQ_INT(gw_soc_pct(0u), 0);
    CHECK_EQ_INT(gw_soc_pct(1u), 1);
    CHECK_EQ_INT(gw_soc_pct(2u), 1);
    CHECK_EQ_INT(gw_soc_pct(3u), 2);
    CHECK_EQ_INT(gw_soc_pct(19u), 10);
    CHECK_EQ_INT(gw_soc_pct(20u), 10);
    CHECK_EQ_INT(gw_soc_pct(21u), 11);
    CHECK_EQ_INT(gw_soc_pct(254u), 127);
    CHECK_EQ_INT(gw_soc_pct(255u), 127);

    CHECK_EQ_INT(gw_batt_low_raw(18u), 1); /* 9.0 % */
    CHECK_EQ_INT(gw_batt_low_raw(19u), 1); /* 9.5 % */
    CHECK_EQ_INT(gw_batt_low_raw(20u), 0); /* 10.0 % */
    CHECK_EQ_INT(gw_batt_low_raw(21u), 0); /* 10.5 % */

    CHECK_EQ_INT(gw_pack_power_kw(3500, -1800), -63);
    CHECK_EQ_INT(gw_pack_power_kw(3500, 450), 16);
    CHECK_EQ_INT(gw_pack_power_kw(3500, -600), -21);
    CHECK_EQ_INT(gw_pack_power_kw(3500, 0), 0);
    CHECK_EQ_INT(gw_pack_power_kw(500, 1100), 6);   /* 5.5 -> 6 */
    CHECK_EQ_INT(gw_pack_power_kw(500, -1100), -6); /* -5.5 -> -6 */
    CHECK_EQ_INT(gw_pack_power_kw(1000, 49), 0);
    CHECK_EQ_INT(gw_pack_power_kw(1000, 50), 1);
    CHECK_EQ_INT(gw_pack_power_kw(1000, -50), -1);
    CHECK_EQ_INT(gw_pack_power_kw(3500, 32767), 127);
    CHECK_EQ_INT(gw_pack_power_kw(3500, -32768), -127);
    CHECK_EQ_INT(gw_pack_power_kw(59755, -2641), -127);
    CHECK_EQ_INT(gw_pack_power_kw(65535, -32768), -127);
}

static void test_cluster_fields_timeout_and_recovery(void)
{
    gw_cluster_t c;
    vg_300_t m;

    gw_cluster_init(&c);
    CHECK(gw_cluster_build(&c, 0u, &m));
    CHECK_EQ_INT(m.speed_valid, 0);
    CHECK_EQ_INT(m.disp_speed_x10, 0);
    CHECK_EQ_INT(m.soc_pct, 0);
    CHECK_EQ_INT(m.batt_low, 1); /* SoC 0 % before any 1A0 */
    CHECK_EQ_INT(m.brake_warn, 0);
    CHECK_EQ_INT(m.pack_power_kw, 0);

    gw_cluster_on_101(&c, 1000u, 5000u);
    CHECK(!gw_cluster_build(&c, 2000u, &m)); /* age 1 ms, waiting for the second frame */
    CHECK_EQ_INT(m.speed_valid, 0);
    CHECK_EQ_INT(m.disp_speed_x10, 0);
    gw_cluster_on_101(&c, 2000u, 5000u);
    CHECK(!gw_cluster_build(&c, 3000u, &m));
    CHECK_EQ_INT(m.speed_valid, 1);
    CHECK_EQ_INT(m.disp_speed_x10, 500);

    gw_cluster_on_130(&c, 1u);
    gw_cluster_on_1a0(&c, 19u, 3500u, -1800);
    CHECK(!gw_cluster_build(&c, 4000u, &m));
    CHECK_EQ_INT(m.speed_valid, 1);
    CHECK_EQ_INT(m.disp_speed_x10, 500);
    CHECK_EQ_INT(m.soc_pct, 10);
    CHECK_EQ_INT(m.batt_low, 1);
    CHECK_EQ_INT(m.brake_warn, 1);
    CHECK_EQ_INT(m.pack_power_kw, -63);

    /* Exactly 30 ms is not "older than 30 ms"; 30.001 ms is. */
    CHECK(!gw_cluster_build(&c, 2000u + 30000u, &m));
    CHECK_EQ_INT(m.speed_valid, 1);
    CHECK(gw_cluster_build(&c, 2000u + 30001u, &m));
    CHECK_EQ_INT(m.speed_valid, 0);
    CHECK_EQ_INT(m.disp_speed_x10, 0);
    /* 0x130 and 0x1A0 do not time out: their latest values stay. */
    CHECK_EQ_INT(m.soc_pct, 10);
    CHECK_EQ_INT(m.batt_low, 1);
    CHECK_EQ_INT(m.brake_warn, 1);
    CHECK_EQ_INT(m.pack_power_kw, -63);

    /* Recovery needs two consecutive valid frames; an invalid one resets the count. */
    uint64_t t = 50000u;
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

    /* A timeout between two valid frames resets the recovery count (F10). */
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
    /* No timeout between these two frames: recovery happens. */
    CHECK(!gw_cluster_tick(&c, 100000u));
    gw_cluster_on_101(&c, 100000u, 2000u);
    CHECK(!gw_cluster_build(&c, 101000u, &m));
    CHECK_EQ_INT(m.speed_valid, 1);
    CHECK_EQ_INT(m.disp_speed_x10, 200);

    /* A steady valid stream never times out. */
    gw_cluster_init(&c);
    gw_cluster_on_101(&c, 1000u, 2000u);
    gw_cluster_on_101(&c, 2000u, 2000u);
    for (int i = 2; i < 12; i++) {
        uint64_t ts = 1000u + (uint64_t)i * 1000u;
        gw_cluster_on_101(&c, ts, 2000u);
        CHECK(!gw_cluster_build(&c, ts + 1000u, &m));
        CHECK_EQ_INT(m.speed_valid, 1);
        CHECK_EQ_INT(m.disp_speed_x10, 200);
    }
}

static void test_doors_content_and_counter(void)
{
    gw_doors_t d;
    uint8_t data[8];
    vg_210_t m;

    gw_doors_init(&d);
    CHECK_EQ_INT(gw_doors_next_frame(&d, data), 0);
    CHECK(vg_unpack_210(data, &m));
    CHECK_EQ_INT(m.counter, 1);
    CHECK_EQ_INT(m.doors, 0);
    CHECK(!gw_doors_set(&d, 0u));
    CHECK(gw_doors_set(&d, VG_DOOR_DRIVER | VG_DOOR_SLIDING));
    CHECK_EQ_INT(gw_doors_next_frame(&d, data), 0);
    CHECK(vg_unpack_210(data, &m));
    CHECK_EQ_INT(m.counter, 2);
    CHECK_EQ_INT(m.doors, VG_DOOR_DRIVER | VG_DOOR_SLIDING);
    for (int expected = 3; expected <= 17; expected++) {
        CHECK_EQ_INT(gw_doors_next_frame(&d, data), 0);
        CHECK(vg_unpack_210(data, &m));
        CHECK_EQ_INT(m.counter, expected & 0x0F);
        CHECK_EQ_INT(m.doors, VG_DOOR_DRIVER | VG_DOOR_SLIDING);
    }
    CHECK_EQ_INT(gw_doors_next_frame(&d, NULL), -1);
}

int main(void)
{
    RUN(test_e2e_every_branch);
    RUN(test_cluster_rounding_and_saturation);
    RUN(test_cluster_fields_timeout_and_recovery);
    RUN(test_doors_content_and_counter);
    printf("SUMMARY pass=%d fail=%d\n", passed, failed);
    return failed == 0 ? 0 : 1;
}
