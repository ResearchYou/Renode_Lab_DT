/* Host unit tests for the trusted chain framing and the pack model.
 *
 * usage: ./test_main [name-substring]
 * Prints PASS name / FAIL name: why (with the values involved) and exits 1 if any test fails.
 */
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include "../common/chain_frame.h"
#include "../common/pack_model.h"

static int failures;
static const char *current;

#define FAIL_AT(...)                                    \
    do {                                                \
        printf("FAIL %s (line %d): ", current, __LINE__); \
        printf(__VA_ARGS__);                            \
        printf("\n");                                   \
        failures++;                                     \
        return;                                         \
    } while (0)

#define CHECK(cond)                       \
    do {                                  \
        if (!(cond)) {                    \
            FAIL_AT("%s", #cond);         \
        }                                 \
    } while (0)

#define CHECK_EQ(actual, expect)                                                                   \
    do {                                                                                           \
        long long a_ = (long long)(actual), e_ = (long long)(expect);                              \
        if (a_ != e_) {                                                                            \
            FAIL_AT("%s = %lld (0x%llx), expected %lld (0x%llx)", #actual, a_, (unsigned long long)a_, \
                    e_, (unsigned long long)e_);                                                   \
        }                                                                                          \
    } while (0)

#define CHECK_NEAR(actual, expect, tol)                                          \
    do {                                                                         \
        double a_ = (actual), e_ = (expect);                                     \
        if (!(a_ - e_ <= (tol) && e_ - a_ <= (tol))) {                           \
            FAIL_AT("%s = %.9f, expected %.9f +- %g", #actual, a_, e_, (double)(tol)); \
        }                                                                        \
    } while (0)

#define PASS() printf("PASS %s\n", current)

/* ---- CRC and frames -------------------------------------------------------------------- */

static uint8_t frame[CHAIN_MAX_FRAME + 1u];
static uint8_t big[CHAIN_MAX_PAYLOAD];
static struct chain_frame parsed;

static void crc_check_value_is_0x29b1(void)
{
    const uint8_t check[] = "123456789";

    CHECK_EQ(chain_crc16(check, 9), 0x29B1);
    CHECK_EQ(chain_crc16(check, 0), 0xFFFF);
    CHECK_EQ(chain_crc16(NULL, 0), 0xFFFF);
    PASS();
}

static void frame_round_trip(void)
{
    const uint8_t payload[5] = {1, 2, 3, 4, 5};
    uint8_t empty[1] = {0};
    size_t n = chain_frame_build(CHAIN_CMD_READ_ONE, 2, payload, 5, frame);

    CHECK_EQ(n, 11);
    CHECK_EQ(frame[0], 0xA5);
    CHECK_EQ(frame[1], 7);
    CHECK_EQ(frame[2], CHAIN_CMD_READ_ONE);
    CHECK_EQ(frame[3], 2);
    CHECK(memcmp(&frame[4], payload, 5) == 0);

    /* Length, command, address and payload are covered by the CRC, sent high byte first. */
    uint16_t want = chain_crc16(&frame[1], 8);
    CHECK_EQ(frame[9], want >> 8);
    CHECK_EQ(frame[10], want & 0xFFu);
    CHECK_EQ(chain_frame_parse(frame, n, &parsed), 0);
    CHECK_EQ(parsed.cmd, CHAIN_CMD_READ_ONE);
    CHECK_EQ(parsed.addr, 2);
    CHECK_EQ(parsed.payload_len, 5);
    CHECK(parsed.payload == &frame[4]);
    CHECK(memcmp(parsed.payload, payload, 5) == 0);
    /* No payload: len is 2 and the CRC covers len, cmd and addr. */
    n = chain_frame_build(CHAIN_CMD_SNAPSHOT, 0, empty, 0, frame);
    CHECK_EQ(n, 6);
    CHECK_EQ(frame[1], 2);
    CHECK_EQ(chain_frame_parse(frame, n, &parsed), 0);
    CHECK_EQ(parsed.payload_len, 0);
    /* The longest payload still fits. */
    memset(big, 0x5A, CHAIN_MAX_PAYLOAD);
    n = chain_frame_build(CHAIN_CMD_PING, 4, big, CHAIN_MAX_PAYLOAD, frame);
    CHECK_EQ(n, CHAIN_MAX_FRAME);
    CHECK_EQ(chain_frame_parse(frame, n, &parsed), 0);
    CHECK_EQ(parsed.payload_len, CHAIN_MAX_PAYLOAD);
    PASS();
}

static void frame_rejects_bad_sync_short_len_and_crc(void)
{
    const uint8_t payload[1] = {0x11};
    size_t n = chain_frame_build(CHAIN_CMD_SET_BALANCE, 3, payload, 1, frame);

    CHECK_EQ(chain_frame_parse(frame, 0, &parsed), CHAIN_ERR_SYNC);
    frame[0] = 0xA4;
    CHECK_EQ(chain_frame_parse(frame, n, &parsed), CHAIN_ERR_SYNC);
    CHECK_EQ(chain_frame_parse(frame, n - 1, &parsed), CHAIN_ERR_SYNC);
    frame[0] = 0xA5;
    CHECK_EQ(chain_frame_parse(frame, n - 1, &parsed), CHAIN_ERR_SHORT); /* one CRC byte missing */
    CHECK_EQ(chain_frame_parse(frame, n - 2, &parsed), CHAIN_ERR_SHORT); /* both missing */
    CHECK_EQ(chain_frame_parse(frame, 1, &parsed), CHAIN_ERR_SHORT);
    frame[1] = 1; /* len 1 is below cmd + addr */
    CHECK_EQ(chain_frame_parse(frame, n, &parsed), CHAIN_ERR_LEN);
    frame[1] = CHAIN_MIN_LEN + CHAIN_MAX_PAYLOAD + 1u;
    CHECK_EQ(chain_frame_parse(frame, n, &parsed), CHAIN_ERR_LEN);
    frame[1] = 3;
    frame[4] ^= 0x01; /* flip the payload byte, the CRC length still fits */
    CHECK_EQ(chain_frame_parse(frame, n, &parsed), CHAIN_ERR_CRC);
    frame[4] ^= 0x01;
    CHECK_EQ(chain_frame_parse(frame, n, &parsed), 0);
    PASS();
}

static void record_round_trip_15_and_19_bytes(void)
{
    const struct chain_record r = {
        .addr = 4,
        .seq = 0x9C, /* 156th SNAPSHOT */
        .mv = {3301, 3302, 3303, 3304},
        .ddegc = {253, 248},
        .status = CHAIN_STATUS_VALID | CHAIN_STATUS_BALANCING,
        .pack_da = -1234,
        .pack_10mv = 53210,
    };
    uint8_t out[CHAIN_RECORD_MAX];
    struct chain_record back;

    CHECK_EQ(chain_rec_encode(&r, 0, out), CHAIN_RECORD_LEN);
    CHECK_EQ(out[0], 4);
    CHECK_EQ(out[1], 0x9C);
    CHECK_EQ((out[2] << 8) | out[3], 3301); /* big-endian */
    CHECK_EQ((out[8] << 8) | out[9], 3304);
    CHECK_EQ((out[10] << 8) | out[11], 253);
    CHECK_EQ((out[12] << 8) | out[13], 248);
    CHECK_EQ(out[14], CHAIN_STATUS_VALID | CHAIN_STATUS_BALANCING);
    CHECK_EQ(chain_rec_decode(out, CHAIN_RECORD_LEN, &back), 0);
    CHECK_EQ(back.addr, 4);
    CHECK_EQ(back.seq, 0x9C);
    CHECK_EQ(back.mv[0], 3301);
    CHECK_EQ(back.mv[3], 3304);
    CHECK_EQ(back.ddegc[0], 253);
    CHECK_EQ(back.ddegc[1], 248);
    CHECK_EQ(back.status, CHAIN_STATUS_VALID | CHAIN_STATUS_BALANCING);
    CHECK_EQ(back.pack_da, 0);
    CHECK_EQ(back.pack_10mv, 0);

    CHECK_EQ(chain_rec_encode(&r, 1, out), CHAIN_RECORD_SHUNT_LEN);
    CHECK_EQ((out[15] << 8) | out[16], 0xFB2Eu); /* -1234 as a big-endian signed value */
    CHECK_EQ((out[17] << 8) | out[18], 0xCFDAu); /* 53210 */
    CHECK_EQ(chain_rec_decode(out, CHAIN_RECORD_SHUNT_LEN, &back), 0);
    CHECK_EQ(back.mv[2], 3303);
    CHECK_EQ(back.pack_da, -1234);
    CHECK_EQ(back.pack_10mv, 53210);

    CHECK_EQ(chain_rec_decode(out, 14, &back), CHAIN_ERR_LEN);
    CHECK_EQ(chain_rec_decode(out, 20, &back), CHAIN_ERR_LEN);
    PASS();
}

/* ---- pack: inputs and profile ---------------------------------------------------------- */

static struct pack_params pp;
static struct pack_state ps;
static struct pack_inputs pin;

static void open_pack(void)
{
    pack_default_params(&pp);
    pack_init(&ps, &pp);
    memset(&pin, 0, sizeof(pin));
    pin.contactor = PACK_CONTACTOR_RUN;
    pin.dis_limit_a = 60.0;
    pin.chg_limit_a = 12.0;
}

static void steps(uint32_t n)
{
    for (uint32_t i = 0; i < n; i++) {
        pack_step(&ps, &pp, &pin);
    }
}

static void pack_defaults_follow_the_spec(void)
{
    pack_default_params(&pp);
    for (int i = 0; i < PACK_CELLS; i++) {
        double cap = i == 5 ? 10.0 : 20.0;
        double r0 = i == 5 ? 0.0032 : 0.0020;
        double soc = i == 5 ? 0.44 : i == 12 ? 0.88 : 0.70;

        CHECK_EQ(pp.cap_ah[i], cap);
        CHECK_EQ(pp.r0[i], r0);
        CHECK_EQ(pp.soc0[i], soc);
    }
    CHECK_EQ(pp.r1, 0.0015);
    CHECK_EQ(pp.tau1_s, 20.0);
    CHECK_EQ(pp.bleed_a, 0.15);
    CHECK_EQ(pp.t_amb, 25.0);
    for (int m = 0; m < PACK_MODULES; m++) {
        CHECK_EQ(pp.c_th[m], 100.0);
        CHECK_EQ(pp.r_th[m], m == 2 ? 3.0 : 1.0);
    }
    PASS();
}

static void ocv_table_points_and_interpolation(void)
{
    CHECK_EQ(pack_ocv(0.0), 3.000);
    CHECK_EQ(pack_ocv(0.05), 3.300);
    CHECK_EQ(pack_ocv(0.5), 3.720);
    CHECK_EQ(pack_ocv(0.95), 4.130);
    CHECK_EQ(pack_ocv(1.0), 4.200);
    /* Halfway markers interpolate linearly. */
    CHECK_NEAR(pack_ocv(0.025), 3.150, 1e-12);
    CHECK_NEAR(pack_ocv(0.65), 3.840, 1e-12);
    CHECK_NEAR(pack_ocv(0.90), 4.070, 1e-12); /* exactly on a point, not past it */
    CHECK_NEAR(pack_ocv(0.925), 4.100, 1e-12);
    /* Just under a point stays in the lower segment. */
    CHECK_NEAR(pack_ocv(0.0499), 3.2994, 1e-12);
    PASS();
}

static void ocv_clamps_outside_0_to_1(void)
{
    CHECK_EQ(pack_ocv(-0.1), 2.400);
    CHECK_EQ(pack_ocv(-1.0), -3.000);
    CHECK_NEAR(pack_ocv(-0.01), 2.940, 1e-12); /* the 6 V per unit slope continues */
    CHECK_EQ(pack_ocv(1.2), 4.200);
    CHECK_EQ(pack_ocv(1000.0), 4.200);
    PASS();
}

static void demand_profile_at_every_boundary(void)
{
    struct {
        uint32_t k;
        double want;
    } const table[] = {
        {0, 0},      {299, 0},     {300, -12},   {1299, -12},  {1300, 0},    {1599, 0},
        {1600, 1.2}, {1601, 5},    {1699, 5},    {1700, 20},   {1799, 20},   {1800, 5},
        {1950, -20}, {2049, -20},  {2050, 5},    {2099, 5},    {2100, 20},
        {2499, 5},   {2500, 20},   {2549, 20},   {2550, -20},  {2649, -20},  {2650, 5},
        {2899, 5},   {2900, 20},   {3049, 5},    {3050, -20},  {3149, -20},  {3150, 5},
        {3299, 5},   {3300, 60},   {3699, 60},   {3700, 60},   {3750, 60},   {3899, 60},
        {3900, 5},   {3999, 5},    {4000, 0},    {5000, 0},
    };

    for (size_t i = 0; i < sizeof(table) / sizeof(table[0]); i++) {
        CHECK_EQ(pack_demand_a(&pp, table[i].k), table[i].want);
    }
    /* Accelerations repeat every 400 ticks through the city phase; nothing overrides them. */
    CHECK_EQ(pack_demand_a(&pp, 2100), 20);
    CHECK_EQ(pack_demand_a(&pp, 2199), 20);
    CHECK_EQ(pack_demand_a(&pp, 2200), 5);
    PASS();
}

static void no_current_while_the_contactors_are_open(void)
{
    open_pack();
    pin.contactor = PACK_CONTACTOR_OFF;
    steps(1000); /* still inside the charge window, so the demand is -12 A */
    CHECK_EQ(ps.demand, -12);
    CHECK_NEAR(ps.v[0], pack_ocv(0.70), 0.0);
    pin.contactor = PACK_CONTACTOR_PRECHARGE;
    steps(1);
    CHECK_EQ(ps.current, 0);
    CHECK_NEAR(ps.temp[0], 25.0, 1e-12);
    pin.contactor = PACK_CONTACTOR_RUN_PRECHARGE_OPEN;
    steps(1);
    CHECK_EQ(ps.current, -12);
    CHECK(ps.temp[0] > 25.0);
    pin.contactor = PACK_CONTACTOR_OFF;
    steps(1);
    CHECK_EQ(ps.current, 0);
    CHECK_EQ(pack_current_da(&ps), 0);
    PASS();
}

static void limits_clamp_the_current_both_ways(void)
{
    open_pack();
    steps(300);
    pin.chg_limit_a = 6.0;
    steps(1);
    CHECK_EQ(ps.demand, -12);
    CHECK_EQ(ps.current, -6);
    pin.chg_limit_a = 20.0; /* allows more charge than the demand */
    steps(1);
    CHECK_EQ(ps.current, -12);
    pin.chg_limit_a = 0.0; /* the classic charge cut-off */
    steps(1);
    CHECK_EQ(ps.current, 0);
    /* The hill from tick 3300: a 30 A discharge limit holds the 60 A demand down. */
    ps.tick = 3300;
    pin.dis_limit_a = 30.0;
    pack_step(&ps, &pp, &pin);
    CHECK_EQ(ps.demand, 60);
    CHECK_EQ(ps.current, 30);
    pin.dis_limit_a = 60.0; /* the limit lifts back */
    pack_step(&ps, &pp, &pin);
    CHECK_EQ(ps.current, 60);
    PASS();
}

/* ---- pack: cells and thermal ----------------------------------------------------------- */

static void coulomb_counting_one_virtual_second_at_12_a(void)
{
    open_pack();
    steps(300); /* the charge starts at the step with tick 300 */
    pack_step(&ps, &pp, &pin);
    CHECK_EQ(ps.current, -12);
    double soc0 = ps.soc[0];
    steps(600); /* exactly 1 virtual minute, 600 x 0.6 pack s */
    /* Charging adds 6% to a 20 Ah cell in that minute. */
    CHECK_NEAR(ps.soc[0] - soc0, 0.06, 1e-12);
    CHECK_NEAR(ps.soc[1] - soc0, 0.06, 1e-12); /* cell 2 starts at the same 70% */
    CHECK_NEAR(ps.soc[12] - 0.88, 0.0601, 1e-12);
    CHECK_NEAR(ps.soc[13] - 0.70, 0.0601, 1e-12);
    /* The aged cell 6 has half the capacity, so the same charge is 12% of it. */
    CHECK_NEAR(ps.soc[5] - 0.44, 0.1202, 1e-12);
    PASS();
}

static void bleed_moves_its_own_cell_only_and_adds_heat(void)
{
    open_pack();
    pin.contactor = PACK_CONTACTOR_OFF;
    pin.bleed_mask[3] = 0x1;
    double soc0 = ps.soc[12];
    steps(600);
    CHECK_NEAR(soc0 - ps.soc[12], 0.15 * 0.6 * 600.0 / (20.0 * 3600.0), 1e-12);
    CHECK_EQ(ps.soc[11], 0.70);
    CHECK_EQ(ps.soc[13], 0.70);
    /* 0.15 A x 4.05 V heats the 100 J/K module towards 0.6075 K above ambient with a 100 s
     * time constant, so after 360 s it has covered about 0.9727 of that: about 0.59 K. */
    double rise = 0.15 * 4.05 * 1.0 * (1.0 - 0.0273237224); /* 1 - e^-3.6 */
    CHECK_NEAR(ps.temp[3] - 25.0, rise, 2e-3);
    CHECK_NEAR(ps.temp[2], 25.0, 1e-9);
    PASS();
}

static void voltage_sags_and_the_rc_pair_relaxes(void)
{
    open_pack();
    pin.contactor = PACK_CONTACTOR_OFF; /* at rest the pair settles at 0 */
    steps(3300); /* the hill starts at tick 3300, so the pair is still 0 */
    pin.contactor = PACK_CONTACTOR_RUN;
    pack_step(&ps, &pp, &pin);
    /* V = OCV(soc after the step) - I R0 - V1, and the pair builds toward I R1 by one step. */
    CHECK_EQ(ps.current, 60);
    CHECK_NEAR(ps.v1[0], 60.0 * 0.0015 * 0.6 / 20.0, 1e-15);
    CHECK_NEAR(ps.v[0], pack_ocv(ps.soc[0]) - 60.0 * 0.002 - ps.v1[0], 1e-15);
    pin.contactor = PACK_CONTACTOR_OFF;
    double v1_before = ps.v1[0];
    steps(34); /* about one tau (20 pack s): the pair keeps (1 - 0.6/20)^34 */
    CHECK_NEAR(ps.v1[0], v1_before * 0.35500867454043444, 1e-6 * v1_before); /* (1 - 0.6/20)^34 */
    steps(700);
    CHECK(ps.v1[0] < 1e-9);
    CHECK_NEAR(ps.v[0], pack_ocv(ps.soc[0]), 1e-7);
    PASS();
}

static void temperature_rises_and_module_3_is_slower(void)
{
    open_pack();
    steps(3300); /* the hill starts at tick 3300 */
    double start2 = ps.temp[2];
    for (int i = 0; i < 2000; i++) { /* 2 virtual minutes on the hill */
        pack_step(&ps, &pp, &pin);
    }
    CHECK(ps.temp[0] > 24.9);
    CHECK(ps.temp[2] > start2);
    /* Module 3 already carries heat from the drive before the hill, so it is the hotter one. */
    CHECK(ps.temp[2] > ps.temp[0]);
    double t0 = ps.temp[0];
    double t2 = ps.temp[2];
    pin.contactor = PACK_CONTACTOR_OFF;
    /* Module 3 sheds heat three times slower, so over a short rest it stays far warmer. */
    steps(6000); /* 1 virtual minute */
    CHECK(ps.temp[2] > ps.temp[0]);
    steps(60667); /* to 10 virtual hours, ten time constants for module 1 */
    CHECK(ps.temp[0] < t0);
    CHECK_NEAR(ps.temp[0], 25.0 + (t0 - 25.0) * 4.539992976e-5, 2e-3);
    CHECK(ps.temp[2] < t2);
    PASS();
}

/* ---- pack: views ----------------------------------------------------------------------- */

static void views_truncate_toward_zero(void)
{
    open_pack();
    memset(&ps, 0, sizeof(ps));
    for (int i = 0; i < PACK_CELLS; i++) {
        ps.v[i] = 10.999;
    }
    ps.v[0] = 0.0009; /* below 1 mV: 0, not clamped */
    ps.v[1] = -0.5;   /* negative cell voltage: 0 */
    ps.temp[0] = 25.09; /* +0.3 degC -> 25.39 degC = 253.9 ddegC */
    ps.temp[1] = 25.04; /* -0.2 degC -> 24.84 degC = 248.4 ddegC */
    ps.current = 12.349;
    CHECK_EQ(pack_current_da(&ps), 123);
    CHECK_EQ(pack_shunt_da(&ps), 118); /* -0.5 A shunt offset */
    CHECK_EQ(pack_cell_mv(&ps, 2), 10999);
    CHECK_EQ(pack_cell_mv(&ps, 0), 0);
    CHECK_EQ(pack_cell_mv(&ps, 1), 0);
    CHECK_EQ(pack_temp_dc(&ps, 0, 0), 253); /* high thermistor: 25.39 degC */
    CHECK_EQ(pack_temp_dc(&ps, 0, 1), 248); /* low thermistor: 24.89 degC */
    CHECK_EQ(pack_temp_dc(&ps, 1, 0), 253);
    CHECK_EQ(pack_temp_dc(&ps, 1, 1), 248); /* 24.84 degC */
    CHECK_EQ(pack_current_da(&ps), 123);
    ps.current = -12.399; /* toward zero, not floor */
    CHECK_EQ(pack_current_da(&ps), -123);
    CHECK_EQ(pack_shunt_da(&ps), -128);
    CHECK_EQ(pack_voltage_10mv(&ps), 15348); /* the two odd cells included */
    ps.v[2] = 70000.0; /* saturates */
    ps.temp[2] = 4000.0;
    ps.current = 4000.0;
    CHECK_EQ(pack_cell_mv(&ps, 2), 65535);
    CHECK_EQ(pack_temp_dc(&ps, 2, 0), 32767);
    CHECK_EQ(pack_current_da(&ps), 32767);
    CHECK_EQ(pack_shunt_da(&ps), 32767);
    CHECK_EQ(pack_voltage_10mv(&ps), 65535);
    ps.temp[3] = -3300.0;
    ps.current = -3300.5;
    CHECK_EQ(pack_temp_dc(&ps, 3, 0), -32768);
    CHECK_EQ(pack_current_da(&ps), -32768);
    CHECK_EQ(pack_shunt_da(&ps), -32768);
    PASS();
}

static void true_soc_is_the_cell_mean(void)
{
    open_pack();
    CHECK_NEAR(pack_true_soc(&ps), (0.70 * 14.0 + 0.44 + 0.88) / 16.0, 1e-15);
    CHECK_NEAR(pack_true_soc(&ps), 0.695, 1e-15);
    steps(1000);
    double sum = 0.0;
    for (int i = 0; i < PACK_CELLS; i++) {
        sum += ps.soc[i];
    }
    CHECK_EQ(pack_true_soc(&ps), sum / 16.0);
    PASS();
}

struct test {
    const char *name;
    void (*fn)(void);
};

static const struct test TESTS[] = {
    {"crc_check_value_is_0x29b1", crc_check_value_is_0x29b1},
    {"frame_round_trip", frame_round_trip},
    {"frame_rejects_bad_sync_short_len_and_crc", frame_rejects_bad_sync_short_len_and_crc},
    {"record_round_trip_15_and_19_bytes", record_round_trip_15_and_19_bytes},
    {"pack_defaults_follow_the_spec", pack_defaults_follow_the_spec},
    {"ocv_table_points_and_interpolation", ocv_table_points_and_interpolation},
    {"ocv_clamps_outside_0_to_1", ocv_clamps_outside_0_to_1},
    {"demand_profile_at_every_boundary", demand_profile_at_every_boundary},
    {"no_current_while_the_contactors_are_open", no_current_while_the_contactors_are_open},
    {"limits_clamp_the_current_both_ways", limits_clamp_the_current_both_ways},
    {"coulomb_counting_one_virtual_second_at_12_a", coulomb_counting_one_virtual_second_at_12_a},
    {"bleed_moves_its_own_cell_only_and_adds_heat", bleed_moves_its_own_cell_only_and_adds_heat},
    {"voltage_sags_and_the_rc_pair_relaxes", voltage_sags_and_the_rc_pair_relaxes},
    {"temperature_rises_and_module_3_is_slower", temperature_rises_and_module_3_is_slower},
    {"views_truncate_toward_zero", views_truncate_toward_zero},
    {"true_soc_is_the_cell_mean", true_soc_is_the_cell_mean},
};

int main(int argc, char **argv)
{
    const char *filter = argc > 1 ? argv[1] : NULL;
    int ran = 0;

    for (size_t i = 0; i < sizeof(TESTS) / sizeof(TESTS[0]); i++) {
        if (filter != NULL && strstr(TESTS[i].name, filter) == NULL) {
            continue;
        }
        current = TESTS[i].name;
        TESTS[i].fn();
        ran++;
    }
    if (failures == 0) {
        printf("%d tests, all passed\n", ran);
    } else {
        printf("%d tests, %d failures\n", ran, failures);
    }
    return failures == 0 ? 0 : 1;
}