/* Host unit tests for the reference BMU protocol core (TODOs 5-8): OCV interpolation, derating
 * tables, the charge latch, coulomb counting and OCV correction, protect timing and balancing.
 *
 * usage: ./test_bms
 * Prints PASS/FAIL per check and exits 0 only when every check passes.
 */
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include "proto.h"
#include "test_common.h"

/* ---- helpers ------------------------------------------------------------------------------ */

static void fill_mv(uint16_t mv[PROTO_CELLS], uint16_t v)
{
    for (int i = 0; i < PROTO_CELLS; i++) {
        mv[i] = v;
    }
}

static void fill_temp(int16_t t[PROTO_MODULES], int16_t v)
{
    for (int m = 0; m < PROTO_MODULES; m++) {
        t[m] = v;
    }
}

static void fill_valid(bool v[PROTO_MODULES], bool val)
{
    for (int m = 0; m < PROTO_MODULES; m++) {
        v[m] = val;
    }
}

static void fill_age(uint32_t a[PROTO_MODULES], uint32_t ms)
{
    for (int m = 0; m < PROTO_MODULES; m++) {
        a[m] = ms;
    }
}

static struct limits limits_at(const uint16_t mv[PROTO_CELLS], const int16_t t[PROTO_MODULES])
{
    struct limits_state ls;
    struct limits lim;
    bool valid[PROTO_MODULES];
    uint32_t age[PROTO_MODULES];

    limits_init(&ls);
    fill_valid(valid, true);
    fill_age(age, 0);
    limits_update(&ls, mv, t, valid, age, &lim);
    return lim;
}

/* ---- OCV table ---------------------------------------------------------------------------- */

static void ocv_point_000(void)
{
    CHECK_NEAR(ocv_mv_from_soc(0.0), 3000.0, 1e-9);
    CHECK_NEAR(soc_from_ocv_mv(3000.0), 0.0, 1e-9);
    PASS();
}

static void ocv_point_005(void)
{
    CHECK_NEAR(ocv_mv_from_soc(0.05), 3300.0, 1e-9);
    CHECK_NEAR(soc_from_ocv_mv(3300.0), 0.05, 1e-9);
    PASS();
}

static void ocv_point_070(void)
{
    CHECK_NEAR(ocv_mv_from_soc(0.70), 3880.0, 1e-9);
    CHECK_NEAR(soc_from_ocv_mv(3880.0), 0.70, 1e-9);
    PASS();
}

static void ocv_point_095(void)
{
    CHECK_NEAR(ocv_mv_from_soc(0.95), 4130.0, 1e-9);
    CHECK_NEAR(soc_from_ocv_mv(4130.0), 0.95, 1e-9);
    PASS();
}

static void ocv_point_100(void)
{
    CHECK_NEAR(ocv_mv_from_soc(1.00), 4200.0, 1e-9);
    CHECK_NEAR(soc_from_ocv_mv(4200.0), 1.00, 1e-9);
    PASS();
}

static void ocv_interp_0_to_5(void)
{
    /* halfway between 0 % (3000) and 5 % (3300) is 2.5 % -> 3150 mV */
    CHECK_NEAR(ocv_mv_from_soc(0.025), 3150.0, 1e-9);
    CHECK_NEAR(soc_from_ocv_mv(3150.0), 0.025, 1e-9);
    PASS();
}

static void ocv_interp_5_to_10(void)
{
    /* halfway between 5 % (3300) and 10 % (3450) is 7.5 % -> 3375 mV */
    CHECK_NEAR(ocv_mv_from_soc(0.075), 3375.0, 1e-6);
    CHECK_NEAR(soc_from_ocv_mv(3375.0), 0.075, 1e-9);
    PASS();
}

static void ocv_interp_90_to_95(void)
{
    /* 92.5 % -> midpoint of 4070 and 4130 = 4100 mV */
    CHECK_NEAR(ocv_mv_from_soc(0.925), 4100.0, 1e-6);
    CHECK_NEAR(soc_from_ocv_mv(4100.0), 0.925, 1e-9);
    PASS();
}

static void ocv_interp_95_to_100(void)
{
    /* 97.5 % -> midpoint of 4130 and 4200 = 4165 mV */
    CHECK_NEAR(ocv_mv_from_soc(0.975), 4165.0, 1e-6);
    CHECK_NEAR(soc_from_ocv_mv(4165.0), 0.975, 1e-9);
    PASS();
}

static void ocv_below_0(void)
{
    /* below 0 % keeps the 0-5 % slope: 6 V per unit SoC */
    CHECK_NEAR(ocv_mv_from_soc(-0.05), 2700.0, 1e-6);
    CHECK_NEAR(ocv_mv_from_soc(-0.10), 2400.0, 1e-6);
    CHECK_NEAR(soc_from_ocv_mv(2700.0), -0.05, 1e-9);
    CHECK_NEAR(soc_from_ocv_mv(2400.0), -0.10, 1e-9);
    PASS();
}

static void ocv_above_100(void)
{
    /* above 100 % the OCV stays flat at 4.200 V */
    CHECK_NEAR(ocv_mv_from_soc(1.10), 4200.0, 1e-9);
    CHECK_NEAR(ocv_mv_from_soc(2.00), 4200.0, 1e-9);
    CHECK_NEAR(soc_from_ocv_mv(4300.0), 1.0, 1e-9);
    PASS();
}

static void ocv_round_trip_table(void)
{
    for (int i = 0; i < OCV_POINTS; i++) {
        double soc = (double)ocv_permille[i] / 1000.0;

        CHECK_NEAR(ocv_mv_from_soc(soc), (double)ocv_mv[i], 1e-6);
        CHECK_NEAR(soc_from_ocv_mv((double)ocv_mv[i]), soc, 1e-9);
    }
    PASS();
}

/* ---- derating tables ---------------------------------------------------------------------- */

static void charge_limit_below_415(void)
{
    uint16_t mv[PROTO_CELLS];
    int16_t t[PROTO_MODULES];
    struct limits lim;

    fill_mv(mv, 3700);
    fill_temp(t, 250);
    lim = limits_at(mv, t);
    CHECK_EQ(lim.chg_da, LIMITS_CHG_MAX_DA);
    PASS();
}

static void charge_limit_at_415(void)
{
    uint16_t mv[PROTO_CELLS];
    int16_t t[PROTO_MODULES];
    struct limits lim;

    fill_mv(mv, 3700);
    mv[12] = 4150;
    fill_temp(t, 250);
    lim = limits_at(mv, t);
    CHECK_EQ(lim.chg_da, LIMITS_CHG_TAPER_DA);
    PASS();
}

static void charge_limit_at_418(void)
{
    uint16_t mv[PROTO_CELLS];
    int16_t t[PROTO_MODULES];
    struct limits lim;

    fill_mv(mv, 3700);
    mv[12] = 4180;
    fill_temp(t, 250);
    lim = limits_at(mv, t);
    CHECK_EQ(lim.chg_da, LIMITS_CHG_LOW_DA);
    PASS();
}

static void charge_limit_at_420(void)
{
    uint16_t mv[PROTO_CELLS];
    int16_t t[PROTO_MODULES];
    struct limits lim;

    fill_mv(mv, 3700);
    mv[12] = 4200;
    fill_temp(t, 250);
    lim = limits_at(mv, t);
    CHECK_EQ(lim.chg_da, 0);
    PASS();
}

static void charge_limit_per_cell_not_average(void)
{
    uint16_t mv[PROTO_CELLS];
    int16_t t[PROTO_MODULES];
    struct limits lim;

    /* One cell at 4.16 V and fifteen at 3.60 V: the average is far below 4.15 V, but the max
     * cell alone sets the taper (F1/F2 per cell, not average). */
    fill_mv(mv, 3600);
    mv[12] = 4160;
    fill_temp(t, 250);
    lim = limits_at(mv, t);
    CHECK_EQ(lim.chg_da, LIMITS_CHG_TAPER_DA);
    PASS();
}

static void discharge_limit_at_310(void)
{
    uint16_t mv[PROTO_CELLS];
    int16_t t[PROTO_MODULES];
    struct limits lim;

    fill_mv(mv, 3500);
    mv[5] = 3100;
    fill_temp(t, 250);
    lim = limits_at(mv, t);
    CHECK_EQ(lim.dis_da, LIMITS_DIS_MAX_DA);
    PASS();
}

static void discharge_limit_at_305(void)
{
    uint16_t mv[PROTO_CELLS];
    int16_t t[PROTO_MODULES];
    struct limits lim;

    fill_mv(mv, 3500);
    mv[5] = 3050;
    fill_temp(t, 250);
    lim = limits_at(mv, t);
    /* midway between 60 A (3.10) and 20 A (3.00) = 40 A */
    CHECK_EQ(lim.dis_da, 400);
    PASS();
}

static void discharge_limit_at_300(void)
{
    uint16_t mv[PROTO_CELLS];
    int16_t t[PROTO_MODULES];
    struct limits lim;

    fill_mv(mv, 3500);
    mv[5] = 3000;
    fill_temp(t, 250);
    lim = limits_at(mv, t);
    CHECK_EQ(lim.dis_da, 200);
    PASS();
}

static void discharge_limit_at_295(void)
{
    uint16_t mv[PROTO_CELLS];
    int16_t t[PROTO_MODULES];
    struct limits lim;

    fill_mv(mv, 3500);
    mv[5] = 2950;
    fill_temp(t, 250);
    lim = limits_at(mv, t);
    /* midway between 20 A (3.00) and 0 A (2.90) = 10 A */
    CHECK_EQ(lim.dis_da, 100);
    PASS();
}

static void discharge_limit_at_290(void)
{
    uint16_t mv[PROTO_CELLS];
    int16_t t[PROTO_MODULES];
    struct limits lim;

    fill_mv(mv, 3500);
    mv[5] = 2900;
    fill_temp(t, 250);
    lim = limits_at(mv, t);
    CHECK_EQ(lim.dis_da, 0);
    PASS();
}

static void discharge_limit_below_290(void)
{
    uint16_t mv[PROTO_CELLS];
    int16_t t[PROTO_MODULES];
    struct limits lim;

    fill_mv(mv, 3500);
    mv[5] = 2850;
    fill_temp(t, 250);
    lim = limits_at(mv, t);
    CHECK_EQ(lim.dis_da, 0);
    PASS();
}

static void discharge_limit_per_cell_min(void)
{
    uint16_t mv[PROTO_CELLS];
    int16_t t[PROTO_MODULES];
    struct limits lim;

    /* One cell low, all others fine: the min cell sets the limit. */
    fill_mv(mv, 3500);
    mv[5] = 2990;
    fill_temp(t, 250);
    lim = limits_at(mv, t);
    CHECK(lim.dis_da < 200 && lim.dis_da > 0);
    PASS();
}

static void discharge_limit_at_50c(void)
{
    uint16_t mv[PROTO_CELLS];
    int16_t t[PROTO_MODULES];
    struct limits lim;

    fill_mv(mv, 3500);
    fill_temp(t, 250);
    t[2] = 500;
    lim = limits_at(mv, t);
    CHECK_EQ(lim.dis_da, LIMITS_DIS_MAX_DA);
    PASS();
}

static void discharge_limit_at_55c(void)
{
    uint16_t mv[PROTO_CELLS];
    int16_t t[PROTO_MODULES];
    struct limits lim;

    fill_mv(mv, 3500);
    fill_temp(t, 250);
    t[2] = 550;
    lim = limits_at(mv, t);
    /* (60 - 55) / 10 = 0.5 -> 30 A */
    CHECK_EQ(lim.dis_da, 300);
    PASS();
}

static void discharge_limit_at_60c(void)
{
    uint16_t mv[PROTO_CELLS];
    int16_t t[PROTO_MODULES];
    struct limits lim;

    fill_mv(mv, 3500);
    fill_temp(t, 250);
    t[2] = 600;
    lim = limits_at(mv, t);
    CHECK_EQ(lim.dis_da, 0);
    PASS();
}

static void discharge_limit_hottest_module(void)
{
    uint16_t mv[PROTO_CELLS];
    int16_t t[PROTO_MODULES];
    struct limits lim;

    /* Only the hottest module matters: 50 C on m1, 55 C on m2 -> 30 A. */
    fill_mv(mv, 3500);
    fill_temp(t, 250);
    t[1] = 500;
    t[2] = 550;
    lim = limits_at(mv, t);
    CHECK_EQ(lim.dis_da, 300);
    PASS();
}

static void discharge_limit_stale_499(void)
{
    uint16_t mv[PROTO_CELLS];
    int16_t t[PROTO_MODULES];
    bool valid[PROTO_MODULES];
    uint32_t age[PROTO_MODULES];
    struct limits_state ls;
    struct limits lim;

    fill_mv(mv, 3500);
    fill_temp(t, 250);
    fill_valid(valid, true);
    fill_age(age, 499);
    age[2] = 499;
    limits_init(&ls);
    limits_update(&ls, mv, t, valid, age, &lim);
    CHECK_EQ(lim.dis_da, LIMITS_DIS_MAX_DA);
    PASS();
}

static void discharge_limit_stale_501(void)
{
    uint16_t mv[PROTO_CELLS];
    int16_t t[PROTO_MODULES];
    bool valid[PROTO_MODULES];
    uint32_t age[PROTO_MODULES];
    struct limits_state ls;
    struct limits lim;

    fill_mv(mv, 3500);
    fill_temp(t, 250);
    fill_valid(valid, true);
    fill_age(age, 0);
    age[2] = 501;
    limits_init(&ls);
    limits_update(&ls, mv, t, valid, age, &lim);
    CHECK_EQ(lim.dis_da, 0);
    PASS();
}

static void discharge_limit_module_invalid(void)
{
    uint16_t mv[PROTO_CELLS];
    int16_t t[PROTO_MODULES];
    bool valid[PROTO_MODULES];
    uint32_t age[PROTO_MODULES];
    struct limits_state ls;
    struct limits lim;

    fill_mv(mv, 3500);
    fill_temp(t, 250);
    fill_valid(valid, true);
    valid[1] = false;
    fill_age(age, 0);
    limits_init(&ls);
    limits_update(&ls, mv, t, valid, age, &lim);
    CHECK_EQ(lim.dis_da, 0);
    PASS();
}

/* ---- charge latch ------------------------------------------------------------------------- */

static void charge_latch_steps_down_only(void)
{
    uint16_t mv[PROTO_CELLS];
    int16_t t[PROTO_MODULES];
    bool valid[PROTO_MODULES];
    uint32_t age[PROTO_MODULES];
    struct limits_state ls;
    struct limits lim;

    fill_mv(mv, 3700);
    fill_temp(t, 250);
    fill_valid(valid, true);
    fill_age(age, 0);
    limits_init(&ls);

    limits_update(&ls, mv, t, valid, age, &lim);
    CHECK_EQ(lim.chg_da, 120);
    mv[12] = 4150;
    limits_update(&ls, mv, t, valid, age, &lim);
    CHECK_EQ(lim.chg_da, 60);
    /* The voltage drops back below 4.15 V: the latch keeps the limit at 6 A. */
    mv[12] = 4100;
    limits_update(&ls, mv, t, valid, age, &lim);
    CHECK_EQ(lim.chg_da, 60);
    mv[12] = 4185;
    limits_update(&ls, mv, t, valid, age, &lim);
    CHECK_EQ(lim.chg_da, 20);
    mv[12] = 4120;
    limits_update(&ls, mv, t, valid, age, &lim);
    CHECK_EQ(lim.chg_da, 20);
    PASS();
}

static void charge_latch_zero_until_released(void)
{
    uint16_t mv[PROTO_CELLS];
    int16_t t[PROTO_MODULES];
    bool valid[PROTO_MODULES];
    uint32_t age[PROTO_MODULES];
    struct limits_state ls;
    struct limits lim;

    fill_mv(mv, 3700);
    fill_temp(t, 250);
    fill_valid(valid, true);
    fill_age(age, 0);
    limits_init(&ls);
    mv[12] = 4200;
    limits_update(&ls, mv, t, valid, age, &lim);
    CHECK_EQ(lim.chg_da, 0);
    mv[12] = 4150;
    limits_update(&ls, mv, t, valid, age, &lim);
    CHECK_EQ(lim.chg_da, 0);
    PASS();
}

static void charge_latch_survives_stale_round(void)
{
    uint16_t mv[PROTO_CELLS];
    int16_t t[PROTO_MODULES];
    bool valid[PROTO_MODULES];
    uint32_t age[PROTO_MODULES];
    struct limits_state ls;
    struct limits lim;

    fill_mv(mv, 3700);
    fill_temp(t, 250);
    fill_valid(valid, true);
    fill_age(age, 0);
    limits_init(&ls);
    mv[12] = 4160;
    limits_update(&ls, mv, t, valid, age, &lim);
    CHECK_EQ(lim.chg_da, 60);
    /* F4: module 3 missing: both limits 0, the latch stays at 6 A */
    valid[2] = false;
    limits_update(&ls, mv, t, valid, age, &lim);
    CHECK_EQ(lim.dis_da, 0);
    CHECK_EQ(lim.chg_da, 0);
    CHECK_EQ(ls.chg_latched_da, 60);
    valid[2] = true;
    limits_update(&ls, mv, t, valid, age, &lim);
    CHECK_EQ(lim.dis_da, LIMITS_DIS_MAX_DA);
    CHECK_EQ(lim.chg_da, 60);
    PASS();
}

static void charge_latch_ends_with_charge(void)
{
    uint16_t mv[PROTO_CELLS];
    int16_t t[PROTO_MODULES];
    bool valid[PROTO_MODULES];
    uint32_t age[PROTO_MODULES];
    struct limits_state ls;
    struct limits lim;

    fill_mv(mv, 3700);
    fill_temp(t, 250);
    fill_valid(valid, true);
    fill_age(age, 0);
    limits_init(&ls);
    mv[12] = 4160;
    limits_update(&ls, mv, t, valid, age, &lim);
    CHECK_EQ(lim.chg_da, 60);
    /* 0 A ends the charge; the latch re-arms once the table is back at 12 A. */
    mv[12] = 4200;
    limits_update(&ls, mv, t, valid, age, &lim);
    CHECK_EQ(lim.chg_da, 0);
    CHECK(!ls.charging);
    mv[12] = 3700;
    limits_update(&ls, mv, t, valid, age, &lim);
    CHECK_EQ(lim.chg_da, 120);
    CHECK(ls.charging);
    PASS();
}

/* ---- coulomb counting and OCV correction -------------------------------------------------- */

/* What one ampere-second takes from the pack SoC, the mean of 15 cells of 20 Ah and the aged one of 10 Ah. */
#define PER_AS ((15.0 / PROTO_CAP_A + 1.0 / PROTO_CAP_AGED_A) / 16.0 / 3600.0)

static void soc_coulomb_count_rest(void)
{
    struct soc_state s;
    uint16_t mv[PROTO_CELLS];

    fill_mv(mv, 3700);
    soc_init(&s);
    soc_update(&s, 0, mv, 100); /* first sample initialises from the default SoC */
    CHECK_NEAR(soc_pack(&s), SOC_INIT_CELL, 1e-9);
    /* 100 A discharge for 1 s (0.1 A units: 1000) takes 1/12 of a unit from a 20 Ah cell and 1/6 from cell 6 */
    for (int k = 0; k < 10; k++) {
        soc_update(&s, 1000, mv, 100);
    }
    CHECK_NEAR(soc_pack(&s), SOC_INIT_CELL - 100.0 * 60.0 * PER_AS, 1e-6);
    PASS();
}

static void soc_coulomb_count_charge(void)
{
    struct soc_state s;
    uint16_t mv[PROTO_CELLS];

    fill_mv(mv, 3700);
    soc_init(&s);
    soc_update(&s, 0, mv, 100);
    /* 12 A charge (0.1 A units: -120) for 10 s */
    for (int k = 0; k < 100; k++) {
        soc_update(&s, -120, mv, 100);
    }
    CHECK_NEAR(soc_pack(&s), SOC_INIT_CELL + 12.0 * 10.0 * 60.0 * PER_AS, 1e-6);
    PASS();
}

static void soc_coulomb_count_known_profile(void)
{
    struct soc_state s;
    uint16_t mv[PROTO_CELLS];
    double want = SOC_INIT_CELL;

    fill_mv(mv, 3700);
    soc_init(&s);
    soc_update(&s, 0, mv, 100);
    /* 5 A discharge for 1 s, 15 A discharge for 2 s, then 10 A charge for 1 s */
    soc_update(&s, 50, mv, 1000);
    soc_update(&s, 150, mv, 2000);
    soc_update(&s, -100, mv, 1000);
    want -= (5.0 * 1.0 + 15.0 * 2.0) * 60.0 * PER_AS;
    want += (10.0 * 1.0) * 60.0 * PER_AS;
    CHECK_NEAR(soc_pack(&s), want, 1e-6);
    PASS();
}

static void soc_ocv_correction_none_at_1_9s(void)
{
    struct soc_state s;
    uint16_t mv[PROTO_CELLS];
    double before;

    fill_mv(mv, 3700); /* OCV(3700) is about 40 % while the start SoC is 72 % */
    soc_init(&s);
    soc_update(&s, 0, mv, 100);
    before = soc_pack(&s);
    /* 1.8 s more of rest (1.9 s in all): no correction yet */
    soc_update(&s, 0, mv, 1800);
    CHECK_NEAR(soc_pack(&s), before, 1e-6);
    PASS();
}

static void soc_ocv_correction_applied_at_2_1s(void)
{
    struct soc_state s;
    uint16_t mv[PROTO_CELLS];
    double want = 0.0;

    fill_mv(mv, 3700);
    soc_init(&s);
    soc_update(&s, 0, mv, 100);
    /* 2.1 s of rest crosses the 2 s window: every cell takes the mean OCV estimate */
    soc_update(&s, 0, mv, 2100);
    for (int i = 0; i < PROTO_CELLS; i++) {
        want += soc_from_ocv_mv(3700.0);
    }
    want /= PROTO_CELLS;
    CHECK_NEAR(soc_pack(&s), want, 1e-6);
    CHECK_NEAR(soc_pack(&s), soc_from_ocv_mv(3700.0), 1e-6);
    PASS();
}

static void soc_ocv_correction_uses_mean_of_cells(void)
{
    struct soc_state s;
    uint16_t mv[PROTO_CELLS];
    double mean = 0.0;

    fill_mv(mv, 3600);
    mv[5] = 3100; /* cell 6 low */
    mv[12] = 4160; /* cell 13 high */
    soc_init(&s);
    soc_update(&s, 0, mv, 100);
    soc_update(&s, 0, mv, 2000);
    for (int i = 0; i < PROTO_CELLS; i++) {
        mean += soc_from_ocv_mv((double)mv[i]);
    }
    mean /= PROTO_CELLS;
    CHECK_NEAR(soc_pack(&s), mean, 1e-6);
    PASS();
}

static void soc_ocv_needs_low_current(void)
{
    struct soc_state s;
    uint16_t mv[PROTO_CELLS];
    double want;

    fill_mv(mv, 3700);
    soc_init(&s);
    soc_update(&s, 0, mv, 100);
    /* 2.1 s at 1 A (0.1 A units: 10 > 5): no OCV correction */
    soc_update(&s, 10, mv, 2100);
    want = SOC_INIT_CELL - 1.0 * 2.1 * 60.0 * PER_AS;
    CHECK_NEAR(soc_pack(&s), want, 1e-6);
    PASS();
}

static void soc_ocv_threshold_current(void)
{
    struct soc_state s;
    uint16_t mv[PROTO_CELLS];

    /* The shunt reads in 0.1 A steps: |I| <= 0.4 A (4) and 0.5 A (5, the largest reading
     * still under 0.55 A) count as rest; 0.6 A (6) does not. */
    fill_mv(mv, 3700);
    soc_init(&s);
    soc_update(&s, 0, mv, 100);
    soc_update(&s, 4, mv, 2100);
    CHECK_NEAR(soc_pack(&s), soc_from_ocv_mv(3700.0), 1e-6);
    soc_init(&s);
    soc_update(&s, 0, mv, 100);
    soc_update(&s, 5, mv, 2100);
    CHECK_NEAR(soc_pack(&s), soc_from_ocv_mv(3700.0), 1e-6);
    soc_init(&s);
    soc_update(&s, 0, mv, 100);
    soc_update(&s, 6, mv, 2100);
    CHECK(soc_pack(&s) > 0.6);
    PASS();
}

/* ---- protect timings ---------------------------------------------------------------------- */

static void protect_no_fault_flags(void)
{
    struct protect_state p;
    uint16_t mv[PROTO_CELLS];
    int16_t t[PROTO_MODULES];
    bool open = false;
    uint32_t flags;

    protect_init(&p);
    fill_mv(mv, 3700);
    fill_temp(t, 250);
    flags = protect_update(&p, 0, mv, t, true, true, 0, &open);
    CHECK_EQ(flags, 0);
    CHECK(!open);
    CHECK_EQ(p.state, PROT_OK);
    PASS();
}

static void protect_ov_at_threshold(void)
{
    struct protect_state p;
    uint16_t mv[PROTO_CELLS];
    int16_t t[PROTO_MODULES];
    bool open = false;
    uint32_t flags;

    protect_init(&p);
    fill_mv(mv, 3700);
    mv[12] = 4200;
    fill_temp(t, 250);
    flags = protect_update(&p, 1000, mv, t, true, true, 0, &open);
    CHECK((flags & BMS_FLAG_OV) != 0);
    CHECK_EQ(p.state, PROT_OV);
    CHECK(open); /* fault latched and |I| <= 50 A: the mains may open */
    PASS();
}

static void protect_ov_just_below(void)
{
    struct protect_state p;
    uint16_t mv[PROTO_CELLS];
    int16_t t[PROTO_MODULES];
    bool open = false;
    uint32_t flags;

    protect_init(&p);
    fill_mv(mv, 3700);
    mv[12] = 4199;
    fill_temp(t, 250);
    flags = protect_update(&p, 1000, mv, t, true, true, 0, &open);
    CHECK_EQ(flags, 0);
    PASS();
}

static void protect_uv_at_threshold(void)
{
    struct protect_state p;
    uint16_t mv[PROTO_CELLS];
    int16_t t[PROTO_MODULES];
    bool open = false;
    uint32_t flags;

    protect_init(&p);
    fill_mv(mv, 3700);
    mv[5] = 2850;
    fill_temp(t, 250);
    flags = protect_update(&p, 1000, mv, t, true, true, 0, &open);
    CHECK((flags & BMS_FLAG_UV) != 0);
    CHECK_EQ(p.state, PROT_UV);
    CHECK(open);
    PASS();
}

static void protect_uv_just_above(void)
{
    struct protect_state p;
    uint16_t mv[PROTO_CELLS];
    int16_t t[PROTO_MODULES];
    bool open = false;
    uint32_t flags;

    protect_init(&p);
    fill_mv(mv, 3700);
    mv[5] = 2851;
    fill_temp(t, 250);
    flags = protect_update(&p, 1000, mv, t, true, true, 0, &open);
    CHECK_EQ(flags, 0);
    PASS();
}

static void protect_ot_at_60c(void)
{
    struct protect_state p;
    uint16_t mv[PROTO_CELLS];
    int16_t t[PROTO_MODULES];
    bool open = false;
    uint32_t flags;

    protect_init(&p);
    fill_mv(mv, 3700);
    fill_temp(t, 250);
    t[2] = 600;
    flags = protect_update(&p, 1000, mv, t, true, true, 0, &open);
    CHECK((flags & BMS_FLAG_OT) != 0);
    CHECK_EQ(p.state, PROT_OT);
    CHECK(open);
    PASS();
}

static void protect_ot_just_below(void)
{
    struct protect_state p;
    uint16_t mv[PROTO_CELLS];
    int16_t t[PROTO_MODULES];
    bool open = false;
    uint32_t flags;

    protect_init(&p);
    fill_mv(mv, 3700);
    fill_temp(t, 250);
    t[2] = 599;
    flags = protect_update(&p, 1000, mv, t, true, true, 0, &open);
    CHECK_EQ(flags, 0);
    PASS();
}

static void protect_comms_loss_sets_flag(void)
{
    struct protect_state p;
    uint16_t mv[PROTO_CELLS];
    int16_t t[PROTO_MODULES];
    bool open = false;
    uint32_t flags;

    protect_init(&p);
    fill_mv(mv, 3700);
    fill_temp(t, 250);
    flags = protect_update(&p, 22000, mv, t, false, true, 0, &open);
    CHECK((flags & BMS_FLAG_COMMS) != 0);
    CHECK_EQ(p.state, PROT_COMMS);
    PASS();
}

static void protect_recover_clears_comms_flag(void)
{
    struct protect_state p;
    uint16_t mv[PROTO_CELLS];
    int16_t t[PROTO_MODULES];
    bool open = false;
    uint32_t flags;

    protect_init(&p);
    fill_mv(mv, 3700);
    fill_temp(t, 250);
    (void)protect_update(&p, 22000, mv, t, false, true, 0, &open);
    /* link back: 0 ms later the state is OK again (limits follow the next 100 ms slot) */
    flags = protect_update(&p, 22800, mv, t, true, true, 0, &open);
    CHECK_EQ(flags, 0);
    CHECK_EQ(p.state, PROT_OK);
    PASS();
}

static void protect_does_not_open_at_51a(void)
{
    struct protect_state p;
    uint16_t mv[PROTO_CELLS];
    int16_t t[PROTO_MODULES];
    bool open = false;

    protect_init(&p);
    fill_mv(mv, 3700);
    fill_temp(t, 250);
    t[2] = 600;
    /* 51 A discharge (0.1 A units: 510 > 500): the fault is latched but the mains stay closed */
    (void)protect_update(&p, 1000, mv, t, true, true, 510, &open);
    CHECK(!open);
    CHECK((p.flags & BMS_FLAG_OT) != 0);
    PASS();
}

static void protect_opens_at_50a(void)
{
    struct protect_state p;
    uint16_t mv[PROTO_CELLS];
    int16_t t[PROTO_MODULES];
    bool open = false;

    protect_init(&p);
    fill_mv(mv, 3700);
    fill_temp(t, 250);
    t[2] = 600;
    (void)protect_update(&p, 1000, mv, t, true, true, 500, &open);
    CHECK(open);
    PASS();
}

static void protect_opens_when_current_drops(void)
{
    struct protect_state p;
    uint16_t mv[PROTO_CELLS];
    int16_t t[PROTO_MODULES];
    bool open = false;

    protect_init(&p);
    fill_mv(mv, 3700);
    fill_temp(t, 250);
    t[2] = 600;
    (void)protect_update(&p, 1000, mv, t, true, true, 510, &open);
    CHECK(!open);
    (void)protect_update(&p, 1100, mv, t, true, true, 300, &open);
    CHECK(open);
    PASS();
}

static void protect_open_is_one_shot(void)
{
    struct protect_state p;
    uint16_t mv[PROTO_CELLS];
    int16_t t[PROTO_MODULES];
    bool open = false;

    protect_init(&p);
    fill_mv(mv, 3700);
    fill_temp(t, 250);
    t[2] = 600;
    (void)protect_update(&p, 1000, mv, t, true, true, 0, &open);
    CHECK(open);
    open = false;
    (void)protect_update(&p, 1100, mv, t, true, true, 0, &open);
    CHECK(!open);
    PASS();
}

static void protect_comms_loss_does_not_open_at_load(void)
{
    struct protect_state p;
    uint16_t mv[PROTO_CELLS];
    int16_t t[PROTO_MODULES];
    bool open = false;

    protect_init(&p);
    fill_mv(mv, 3700);
    fill_temp(t, 250);
    /* F4: link down, even with no load: flag, no opening (the limits zero instead) */
    (void)protect_update(&p, 22000, mv, t, false, true, 0, &open);
    CHECK(!open);
    CHECK((p.flags & BMS_FLAG_COMMS) != 0);
    PASS();
}

/* ---- balancing selection ------------------------------------------------------------------ */

static void balance_bleeds_over_15mv(void)
{
    struct balance_state b;
    struct limits_state ls;
    uint16_t mv[PROTO_CELLS];

    fill_mv(mv, 3700);
    mv[12] = 3720; /* cell 13: +20 mV over the module 4 minimum */
    balance_init(&b);
    limits_init(&ls);
    balance_update(&b, 1000, mv, &ls, 0);
    CHECK_EQ(b.mask[3], 0x01);
    CHECK_EQ(b.mask[0], 0);
    CHECK(b.active);
    PASS();
}

static void balance_threshold_boundary(void)
{
    struct balance_state b;
    struct limits_state ls;
    uint16_t mv[PROTO_CELLS];

    fill_mv(mv, 3700);
    mv[12] = 3715; /* exactly 15 mV: not bled */
    balance_init(&b);
    limits_init(&ls);
    balance_update(&b, 1000, mv, &ls, 0);
    CHECK_EQ(b.mask[3], 0);
    mv[12] = 3716;
    balance_update(&b, 2000, mv, &ls, 0);
    CHECK_EQ(b.mask[3], 0x01);
    PASS();
}

static void balance_at_most_two_per_module(void)
{
    struct balance_state b;
    struct limits_state ls;
    uint16_t mv[PROTO_CELLS];

    fill_mv(mv, 3700);
    mv[0] = 3740;
    mv[1] = 3760;
    mv[2] = 3780;
    mv[3] = 3790;
    balance_init(&b);
    limits_init(&ls);
    balance_update(&b, 1000, mv, &ls, 0);
    CHECK_EQ(b.mask[0], 0x0C); /* the two highest cells of the module */
    CHECK_EQ(__builtin_popcount(b.mask[0]), 2);
    PASS();
}

static void balance_stops_within_5mv(void)
{
    struct balance_state b;
    struct limits_state ls;
    uint16_t mv[PROTO_CELLS];

    fill_mv(mv, 3700);
    mv[12] = 3720;
    balance_init(&b);
    limits_init(&ls);
    balance_update(&b, 1000, mv, &ls, 0);
    CHECK_EQ(b.mask[3], 0x01);
    mv[12] = 3708; /* 8 mV above: already bleeding, keeps going */
    balance_update(&b, 2000, mv, &ls, 0);
    CHECK_EQ(b.mask[3], 0x01);
    mv[12] = 3704; /* 4 mV above: within the 5 mV stop band */
    balance_update(&b, 3000, mv, &ls, 0);
    CHECK_EQ(b.mask[3], 0);
    PASS();
}

static void balance_none_during_discharge(void)
{
    struct balance_state b;
    struct limits_state ls;
    uint16_t mv[PROTO_CELLS];

    fill_mv(mv, 3700);
    mv[12] = 3740;
    balance_init(&b);
    limits_init(&ls);
    balance_update(&b, 1000, mv, &ls, 0);
    CHECK_EQ(b.mask[3], 0x01);
    /* discharge (5 A): cleared at the next re-evaluation and not re-selected */
    balance_update(&b, 2000, mv, &ls, 50);
    CHECK_EQ(b.mask[3], 0);
    CHECK(!b.active);
    PASS();
}

static void balance_none_during_charge_before_taper(void)
{
    struct balance_state b;
    struct limits_state ls;
    uint16_t mv[PROTO_CELLS];
    struct limits lim;

    fill_mv(mv, 3700);
    mv[12] = 3740;
    balance_init(&b);
    limits_init(&ls);
    /* charging at 12 A with the latch at 12 A: not the taper yet */
    (void)limits_update(&ls, mv, (const int16_t[PROTO_MODULES]){250, 250, 250, 250},
                        (const bool[PROTO_MODULES]){true, true, true, true},
                        (const uint32_t[PROTO_MODULES]){0, 0, 0, 0}, &lim);
    balance_update(&b, 1000, mv, &ls, -120);
    CHECK_EQ(b.mask[3], 0);
    PASS();
}

static void balance_in_charge_taper(void)
{
    struct balance_state b;
    struct limits_state ls;
    uint16_t mv[PROTO_CELLS];
    struct limits lim;
    int16_t t[PROTO_MODULES];
    bool valid[PROTO_MODULES];
    uint32_t age[PROTO_MODULES];

    fill_mv(mv, 3700);
    mv[12] = 4160;
    fill_temp(t, 250);
    fill_valid(valid, true);
    fill_age(age, 0);
    balance_init(&b);
    limits_init(&ls);
    (void)limits_update(&ls, mv, t, valid, age, &lim);
    CHECK_EQ(lim.chg_da, 60); /* taper latched */
    balance_update(&b, 1000, mv, &ls, -60);
    CHECK_EQ(b.mask[3], 0x01);
    PASS();
}

static void balance_reevaluated_every_1s(void)
{
    struct balance_state b;
    struct limits_state ls;
    uint16_t mv[PROTO_CELLS];

    fill_mv(mv, 3700);
    mv[12] = 3740;
    balance_init(&b);
    limits_init(&ls);
    balance_update(&b, 1000, mv, &ls, 0);
    CHECK_EQ(b.mask[3], 0x01);
    /* the cell drops to 4 mV over before the next 1 s tick: the mask stays until re-evaluated */
    mv[12] = 3704;
    balance_update(&b, 1500, mv, &ls, 0);
    CHECK_EQ(b.mask[3], 0x01);
    balance_update(&b, 2000, mv, &ls, 0);
    CHECK_EQ(b.mask[3], 0x00);
    PASS();
}

static void balance_allowed_predicate(void)
{
    struct limits_state ls;

    limits_init(&ls);
    CHECK(balance_allowed(&ls, 0));
    CHECK(balance_allowed(&ls, 5));
    CHECK(!balance_allowed(&ls, 6));
    CHECK(!balance_allowed(&ls, 50));
    CHECK(!balance_allowed(&ls, -120)); /* charge, not taper */
    ls.chg_latched_da = 60;
    CHECK(balance_allowed(&ls, -60)); /* charge taper */
    CHECK(balance_allowed(&ls, -10));
    PASS();
}

struct check {
    const char *name;
    void (*fn)(void);
};

int proto_run_checks(void)
{
    static const struct check checks[] = {
        {"ocv_point_000", ocv_point_000},
        {"ocv_point_005", ocv_point_005},
        {"ocv_point_070", ocv_point_070},
        {"ocv_point_095", ocv_point_095},
        {"ocv_point_100", ocv_point_100},
        {"ocv_interp_0_to_5", ocv_interp_0_to_5},
        {"ocv_interp_5_to_10", ocv_interp_5_to_10},
        {"ocv_interp_90_to_95", ocv_interp_90_to_95},
        {"ocv_interp_95_to_100", ocv_interp_95_to_100},
        {"ocv_below_0", ocv_below_0},
        {"ocv_above_100", ocv_above_100},
        {"ocv_round_trip_table", ocv_round_trip_table},
        {"charge_limit_below_415", charge_limit_below_415},
        {"charge_limit_at_415", charge_limit_at_415},
        {"charge_limit_at_418", charge_limit_at_418},
        {"charge_limit_at_420", charge_limit_at_420},
        {"charge_limit_per_cell_not_average", charge_limit_per_cell_not_average},
        {"discharge_limit_at_310", discharge_limit_at_310},
        {"discharge_limit_at_305", discharge_limit_at_305},
        {"discharge_limit_at_300", discharge_limit_at_300},
        {"discharge_limit_at_295", discharge_limit_at_295},
        {"discharge_limit_at_290", discharge_limit_at_290},
        {"discharge_limit_below_290", discharge_limit_below_290},
        {"discharge_limit_per_cell_min", discharge_limit_per_cell_min},
        {"discharge_limit_at_50c", discharge_limit_at_50c},
        {"discharge_limit_at_55c", discharge_limit_at_55c},
        {"discharge_limit_at_60c", discharge_limit_at_60c},
        {"discharge_limit_hottest_module", discharge_limit_hottest_module},
        {"discharge_limit_stale_499", discharge_limit_stale_499},
        {"discharge_limit_stale_501", discharge_limit_stale_501},
        {"discharge_limit_module_invalid", discharge_limit_module_invalid},
        {"charge_latch_steps_down_only", charge_latch_steps_down_only},
        {"charge_latch_zero_until_released", charge_latch_zero_until_released},
        {"charge_latch_ends_with_charge", charge_latch_ends_with_charge},
        {"charge_latch_survives_stale_round", charge_latch_survives_stale_round},
        {"soc_coulomb_count_rest", soc_coulomb_count_rest},
        {"soc_coulomb_count_charge", soc_coulomb_count_charge},
        {"soc_coulomb_count_known_profile", soc_coulomb_count_known_profile},
        {"soc_ocv_correction_none_at_1_9s", soc_ocv_correction_none_at_1_9s},
        {"soc_ocv_correction_applied_at_2_1s", soc_ocv_correction_applied_at_2_1s},
        {"soc_ocv_correction_uses_mean_of_cells", soc_ocv_correction_uses_mean_of_cells},
        {"soc_ocv_needs_low_current", soc_ocv_needs_low_current},
        {"soc_ocv_threshold_current", soc_ocv_threshold_current},
        {"protect_no_fault_flags", protect_no_fault_flags},
        {"protect_ov_at_threshold", protect_ov_at_threshold},
        {"protect_ov_just_below", protect_ov_just_below},
        {"protect_uv_at_threshold", protect_uv_at_threshold},
        {"protect_uv_just_above", protect_uv_just_above},
        {"protect_ot_at_60c", protect_ot_at_60c},
        {"protect_ot_just_below", protect_ot_just_below},
        {"protect_comms_loss_sets_flag", protect_comms_loss_sets_flag},
        {"protect_recover_clears_comms_flag", protect_recover_clears_comms_flag},
        {"protect_does_not_open_at_51a", protect_does_not_open_at_51a},
        {"protect_opens_at_50a", protect_opens_at_50a},
        {"protect_opens_when_current_drops", protect_opens_when_current_drops},
        {"protect_open_is_one_shot", protect_open_is_one_shot},
        {"protect_comms_loss_does_not_open_at_load", protect_comms_loss_does_not_open_at_load},
        {"balance_bleeds_over_15mv", balance_bleeds_over_15mv},
        {"balance_threshold_boundary", balance_threshold_boundary},
        {"balance_at_most_two_per_module", balance_at_most_two_per_module},
        {"balance_stops_within_5mv", balance_stops_within_5mv},
        {"balance_none_during_discharge", balance_none_during_discharge},
        {"balance_none_during_charge_before_taper", balance_none_during_charge_before_taper},
        {"balance_in_charge_taper", balance_in_charge_taper},
        {"balance_reevaluated_every_1s", balance_reevaluated_every_1s},
        {"balance_allowed_predicate", balance_allowed_predicate},
    };

    for (size_t i = 0; i < sizeof(checks) / sizeof(checks[0]); i++) {
        t_current = checks[i].name;
        checks[i].fn();
    }
    return t_failures;
}