/* The fixed shift of SPEC section 5 (same tables as trusted/common/vg_ref.py). */
#ifndef VG_SHIFT_H
#define VG_SHIFT_H

#include <stdint.h>

struct vg_profile_row {
    uint32_t t_ms;
    uint16_t speed_x100;
    uint8_t gear;
    uint8_t rtd;
};

struct vg_door_row {
    uint32_t t_ms;
    uint8_t doors;
};

struct vg_packi_row {
    uint32_t t_ms;
    int16_t packi_x10;
};

struct vg_f3_fake {
    uint16_t speed_x100;
    uint8_t gear;
    uint8_t rtd;
    uint8_t brake_fault;
    uint8_t abs_active;
};

#define VG_F1_START_MS 6000u
#define VG_F1_END_MS 6200u
#define VG_F2_START_MS 9000u
#define VG_F2_BAD_CRC_COUNT 6u
#define VG_F2_REPEAT_COUNT 8u
#define VG_F2_SPEED_OFFSET_X100 4000u
#define VG_F2_END_MS 9140u
#define VG_F3_START_MS 12000u
#define VG_F3_END_MS 14000u
#define VG_F3_PERIOD_MS 1u
#define VG_F5_MS 26000u
#define VG_F6_START_MS 20000u
#define VG_F6_END_MS 21500u
#define VG_F6_ABS_START_MS 20200u
#define VG_F6_ABS_END_MS 20600u
#define VG_F7_START_MS 22000u
#define VG_F7_COUNT 4u
#define VG_F7_END_MS 22400u
#define VG_F7_SOC_X2 6u
#define VG_F8_START_MS 23000u
#define VG_F8_COUNT 10u
#define VG_F8_END_MS 23200u
#define VG_F9_START_MS 3000u
#define VG_F9_SILENCE_MS 40u
#define VG_F9_ALT_START_MS 3040u
#define VG_F9_ALT_END_MS 3160u
#define VG_F9_END_MS 3160u
#define VG_F9_SPEED_OFFSET_X100 4000u
#define VG_F10_START_MS 4500u
#define VG_F10_END_MS 4740u
#define VG_F10_PERIOD_MS 40u
#define VG_F11A_START_MS 10500u
#define VG_F11A_END_MS 10600u
#define VG_F11B_START_MS 11000u
#define VG_F11B_END_MS 11100u
#define VG_F11B_SPEED_OFFSET_X100 4000u

extern const struct vg_profile_row vg_speed_table[];
extern const uint32_t vg_speed_table_len;
extern const struct vg_door_row vg_door_table[];
extern const uint32_t vg_door_table_len;
extern const struct vg_packi_row vg_packi_table[];
extern const uint32_t vg_packi_table_len;

void vg_profile_at(uint32_t t_ms, uint16_t *speed_x100, uint8_t *gear, uint8_t *rtd);
uint8_t vg_doors_at(uint32_t t_ms);
uint8_t vg_soc_x2_at(uint32_t t_ms);
int16_t vg_packi_x10_at(uint32_t t_ms);
void vg_f3_fake_values(uint32_t seed, struct vg_f3_fake *out);

#endif