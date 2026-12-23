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
#define VG_F2_END_MS 9050u
#define VG_F3_START_MS 12000u
#define VG_F3_END_MS 14000u
#define VG_F3_PERIOD_MS 1u
#define VG_F5_MS 26000u

extern const struct vg_profile_row vg_speed_table[];
extern const uint32_t vg_speed_table_len;
extern const struct vg_door_row vg_door_table[];
extern const uint32_t vg_door_table_len;

void vg_profile_at(uint32_t t_ms, uint16_t *speed_x100, uint8_t *gear, uint8_t *rtd);
uint8_t vg_doors_at(uint32_t t_ms);
void vg_f3_fake_values(uint32_t seed, struct vg_f3_fake *out);

#endif