/* Host unit tests for the VanGate codec. Prints PASS/FAIL lines and SUMMARY pass=N fail=M. */
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include "../common/vg_codec.h"
#include "../common/vangate_dbc.h"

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
            printf("FAIL %s line %d: %s = %lld (0x%llx), expected %lld (0x%llx)\n",    \
                   __func__, __LINE__, #actual, a_, (unsigned long long)a_, e_,        \
                   (unsigned long long)e_);                                            \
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

static void test_crc_j1850_check_value(void)
{
    const uint8_t check[] = "123456789";

    CHECK_EQ_INT(vg_crc8_j1850(check, 9), 0x4Bu);
    CHECK_EQ_INT(vg_crc8_j1850((const uint8_t *)"", 0), 0x00u);
}

static void test_e2e_crc_covers_data_id(void)
{
    uint8_t a[8] = {0}, b[8] = {0};

    a[0] = 0x12;
    b[0] = 0x12;
    CHECK(vg_e2e_crc8(VG_MSG_VCU_SPEED_DATA_ID, a) != vg_e2e_crc8(VG_MSG_BMS_STATUS_DATA_ID, b));
    b[7] = 0xAA; /* byte 7 is not part of the CRC input */
    CHECK_EQ_INT(vg_e2e_crc8(VG_MSG_VCU_SPEED_DATA_ID, a), vg_e2e_crc8(VG_MSG_VCU_SPEED_DATA_ID, b));
}

static void test_101_layout_and_roundtrip(void)
{
    uint8_t d[8];
    vg_101_t m = {.counter = 0xA, .veh_speed_x100 = 5000, .gear = 5, .ready_to_drive = 1};
    vg_101_t out;

    CHECK_EQ_INT(vg_pack_101(d, &m), 0);
    CHECK_EQ_INT(d[0], 0x0A);
    CHECK_EQ_INT(d[1], 0x13);
    CHECK_EQ_INT(d[2], 0x88);
    CHECK_EQ_INT(d[3], 0xB0);
    CHECK_EQ_INT(d[4], 0);
    CHECK_EQ_INT(d[5], 0);
    CHECK_EQ_INT(d[6], 0);
    CHECK_EQ_INT(d[7], vg_e2e_crc8(VG_MSG_VCU_SPEED_DATA_ID, d));
    CHECK(vg_unpack_101(d, &out));
    CHECK_EQ_INT(out.counter, m.counter);
    CHECK_EQ_INT(out.veh_speed_x100, m.veh_speed_x100);
    CHECK_EQ_INT(out.gear, m.gear);
    CHECK_EQ_INT(out.ready_to_drive, m.ready_to_drive);
    d[7] ^= 0x01;
    CHECK(!vg_unpack_101(d, &out));
    CHECK_EQ_INT(out.veh_speed_x100, m.veh_speed_x100);
}

static void test_110_boundary_packing(void)
{
    uint8_t d[8];
    vg_110_t m = {.counter = 3, .wheel_fl = 0xABC, .wheel_fr = 0x123, .wheel_rl = 0xFED, .wheel_rr = 0x456};
    vg_110_t out;

    CHECK_EQ_INT(vg_pack_110(d, &m), 0);
    CHECK_EQ_INT(d[0], 0x03);
    CHECK_EQ_INT(d[1], 0xAB); /* FL high 8 bits */
    CHECK_EQ_INT(d[2], 0xC1); /* FL low 4 bits, FR high 4 bits */
    CHECK_EQ_INT(d[3], 0x23); /* FR low 8 bits */
    CHECK_EQ_INT(d[4], 0xFE);
    CHECK_EQ_INT(d[5], 0xD4); /* RL low nibble high, RR high nibble low */
    CHECK_EQ_INT(d[6], 0x56);
    CHECK(vg_unpack_110(d, &out));
    CHECK_EQ_INT(out.wheel_fl, m.wheel_fl);
    CHECK_EQ_INT(out.wheel_fr, m.wheel_fr);
    CHECK_EQ_INT(out.wheel_rl, m.wheel_rl);
    CHECK_EQ_INT(out.wheel_rr, m.wheel_rr);
}

static void test_130_210_and_310_doors(void)
{
    uint8_t d[8];
    vg_130_t s = {.counter = 1, .brake_fault = 1, .abs_active = 0};
    vg_130_t so;
    vg_210_t g = {.counter = 7, .doors = VG_DOOR_DRIVER | VG_DOOR_SLIDING};
    vg_210_t go;
    vg_310_t b = {.doors = VG_DOOR_DRIVER | VG_DOOR_PASSENGER | VG_DOOR_SLIDING | VG_DOOR_REAR};
    vg_310_t bo;

    CHECK_EQ_INT(vg_pack_130(d, &s), 0);
    CHECK_EQ_INT(d[1], 0x80);
    CHECK(vg_unpack_130(d, &so));
    CHECK_EQ_INT(so.brake_fault, 1);
    CHECK_EQ_INT(so.abs_active, 0);

    CHECK_EQ_INT(vg_pack_210(d, &g), 0);
    CHECK_EQ_INT(d[1], 0x05);
    CHECK(vg_unpack_210(d, &go));
    CHECK_EQ_INT(go.doors, g.doors);
    CHECK_EQ_INT(go.counter, 7);

    CHECK_EQ_INT(vg_pack_310(d, &b), 0);
    CHECK_EQ_INT(d[0], 0x0F);
    CHECK(vg_unpack_310(d, &bo));
    CHECK_EQ_INT(bo.doors, b.doors);
}

static void test_1a0_signed_and_values(void)
{
    uint8_t d[8];
    vg_1a0_t m = {.counter = 4, .soc_x2 = 19, .packv_x10 = 3500, .packi_x10 = -1800};
    vg_1a0_t out;

    CHECK_EQ_INT(vg_pack_1a0(d, &m), 0);
    CHECK(vg_unpack_1a0(d, &out));
    CHECK_EQ_INT(out.soc_x2, 19);
    CHECK_EQ_INT(out.packv_x10, 3500);
    CHECK_EQ_INT(out.packi_x10, -1800);
    CHECK_EQ_INT(d[2], 0x0D); /* 3500 */
    CHECK_EQ_INT(d[3], 0xAC);
    CHECK_EQ_INT(d[4], 0xF8); /* -1800 */
    CHECK_EQ_INT(d[5], 0xF8);
}

static void test_300_intel_roundtrip(void)
{
    uint8_t d[8];
    vg_300_t m = {.counter = 9, .disp_speed_x10 = 500, .soc_pct = 78, .speed_valid = 1,
                  .brake_warn = 1, .batt_low = 0, .pack_power_kw = -63};
    vg_300_t out;

    CHECK_EQ_INT(vg_pack_300(d, &m), 0);
    CHECK_EQ_INT(d[0], 0xF4); /* 500 & 0xFF */
    CHECK_EQ_INT(d[1] & 0x0F, 0x01); /* 500 >> 8 */
    CHECK_EQ_INT(d[3], 0x09); /* counter in byte 3 bits 3..0 */
    CHECK_EQ_INT(d[4], 0xC1); /* -63 kW, signed 8 bit */
    CHECK(vg_unpack_300(d, &out));
    CHECK_EQ_INT(out.pack_power_kw, -63);
    CHECK_EQ_INT(out.counter, m.counter);
    CHECK_EQ_INT(out.disp_speed_x10, m.disp_speed_x10);
    CHECK_EQ_INT(out.soc_pct, m.soc_pct);
    CHECK_EQ_INT(out.speed_valid, m.speed_valid);
    CHECK_EQ_INT(out.brake_warn, m.brake_warn);
    CHECK_EQ_INT(out.batt_low, m.batt_low);
}

static void test_invalid_values_rejected(void)
{
    uint8_t d[8];
    vg_101_t a = {.counter = 16, .veh_speed_x100 = 0, .gear = 0, .ready_to_drive = 0};
    vg_110_t b = {.counter = 0, .wheel_fl = 4096, .wheel_fr = 0, .wheel_rl = 0, .wheel_rr = 0};
    vg_300_t c = {.counter = 0, .disp_speed_x10 = 4096, .soc_pct = 0, .speed_valid = 0,
                  .brake_warn = 0, .batt_low = 0, .pack_power_kw = 0};

    CHECK_EQ_INT(vg_pack_101(d, &a), -1);
    CHECK_EQ_INT(vg_pack_110(d, &b), -1);
    CHECK_EQ_INT(vg_pack_300(d, &c), -1);
    CHECK_EQ_INT(vg_pack_101(d, NULL), -1);
    CHECK(!vg_unpack_101(NULL, &a));
}

static void test_codec_each_unused_bit_zero(void)
{
    uint8_t d[8];
    vg_101_t a = {.counter = 0, .veh_speed_x100 = 0, .gear = 0, .ready_to_drive = 0};
    vg_110_t b = {.counter = 0, .wheel_fl = 0, .wheel_fr = 0, .wheel_rl = 0, .wheel_rr = 0};
    vg_130_t c = {.counter = 0, .brake_fault = 0, .abs_active = 0};
    vg_1a0_t e = {.counter = 0, .soc_x2 = 0, .packv_x10 = 0, .packi_x10 = 0};
    vg_210_t f = {.counter = 0, .doors = 0};
    vg_300_t g = {.counter = 0, .disp_speed_x10 = 0, .soc_pct = 0, .speed_valid = 0,
                  .brake_warn = 0, .batt_low = 0, .pack_power_kw = 0};
    vg_310_t h = {.doors = 0};

    CHECK_EQ_INT(vg_pack_101(d, &a), 0);
    for (int i = 0; i < 7; i++) CHECK_EQ_INT(d[i], 0);
    CHECK_EQ_INT(vg_pack_110(d, &b), 0);
    for (int i = 0; i < 7; i++) CHECK_EQ_INT(d[i], 0);
    CHECK_EQ_INT(vg_pack_130(d, &c), 0);
    for (int i = 0; i < 4; i++) CHECK_EQ_INT(d[i], 0);
    CHECK_EQ_INT(vg_pack_1a0(d, &e), 0);
    for (int i = 0; i < 7; i++) CHECK_EQ_INT(d[i], 0);
    CHECK_EQ_INT(vg_pack_210(d, &f), 0);
    for (int i = 0; i < 7; i++) CHECK_EQ_INT(d[i], 0);
    CHECK_EQ_INT(vg_pack_300(d, &g), 0);
    for (int i = 0; i < 8; i++) CHECK_EQ_INT(d[i], 0);
    CHECK_EQ_INT(vg_pack_310(d, &h), 0);
    for (int i = 0; i < 8; i++) CHECK_EQ_INT(d[i], 0);
}

int main(void)
{
    RUN(test_crc_j1850_check_value);
    RUN(test_e2e_crc_covers_data_id);
    RUN(test_101_layout_and_roundtrip);
    RUN(test_110_boundary_packing);
    RUN(test_130_210_and_310_doors);
    RUN(test_1a0_signed_and_values);
    RUN(test_300_intel_roundtrip);
    RUN(test_invalid_values_rejected);
    RUN(test_codec_each_unused_bit_zero);
    printf("SUMMARY pass=%d fail=%d\n", passed, failed);
    return failed == 0 ? 0 : 1;
}