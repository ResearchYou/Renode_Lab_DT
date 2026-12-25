/* The shift: the order of events is fixed, the times and values are drawn. */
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

/* When each fault starts (ms of the shift) and the values it carries: drawn per run from the
 * shift seed by vg_plan_init, on the grid of the message it disturbs. */
struct vg_plan {
    uint32_t base_us; /* all trusted nodes start this much after the gateway: 0..49.5 ms */
    uint32_t f1_start_ms;
    uint32_t f2_start_ms;
    uint32_t f3_start_ms;
    uint32_t f6_start_ms;
    uint32_t f7_start_ms;
    uint32_t f8_start_ms;
    uint32_t f9_start_ms;
    uint32_t f10_start_ms;
    uint32_t f11a_start_ms;
    uint32_t f11b_start_ms;
    uint32_t f12_start_ms;
    uint8_t soc_start_x2;
    uint16_t packv_x10;
    int16_t half_packi_x10; /* with VG_HALF_PACKV_X10: a power of -(k + 0.5) kW */
    uint32_t wrong_key_xor[3];
    uint8_t fc_block_size;
    uint8_t fc_stmin_ms;
    uint32_t fc_delay_ms;
    /* The tester's order, so that no answer follows from the number of the request. */
    uint8_t wrong_keys[4]; /* wrong keys before the right one: three unlocks before the lockout, one after */
    uint32_t extra_writes; /* one bit per place where a write may be asked for */
    uint8_t s3_first;      /* 1: first the silence that ends the session, then the one that does not */
    /* F14: signals beyond the range of the cluster's fields, and the tester's other flow controls. */
    uint32_t f14_start_ms;
    uint16_t f14_speed_x100;
    int16_t f14_packi_x10; /* first with this sign (over +127 kW), then negated */
    uint8_t fc_stmin_us;   /* STmin F7 to F9: 700 to 900 us */
};
extern struct vg_plan vg_plan;

#define VG_F1_START_MS (vg_plan.f1_start_ms)
#define VG_F1_END_MS (vg_plan.f1_start_ms + 200u)
#define VG_F2_START_MS (vg_plan.f2_start_ms)
#define VG_F2_BAD_CRC_COUNT 6u
#define VG_F2_REPEAT_COUNT 8u
#define VG_F2_SPEED_OFFSET_X100 4000u
#define VG_F2_END_MS (vg_plan.f2_start_ms + 140u)
#define VG_F3_START_MS (vg_plan.f3_start_ms)
#define VG_F3_END_MS 14000u
#define VG_F3_PERIOD_MS 1u
#define VG_TESTER_START_MS 14500u
#define VG_HALF_START_MS 24000u /* PackPower of -(k + 0.5) kW: the rounding rule's own case */
#define VG_HALF_END_MS 25000u
#define VG_HALF_PACKV_X10 2500u
#define VG_SOC10_START_MS 25000u /* SoC exactly 10.0 % until F5 (9.5 %) */
#define VG_F5_MS 26000u
#define VG_F6_START_MS (vg_plan.f6_start_ms)
#define VG_F6_END_MS 21500u
#define VG_F6_ABS_START_MS (vg_plan.f6_start_ms + 200u)
#define VG_F6_ABS_END_MS (vg_plan.f6_start_ms + 600u)
#define VG_F7_START_MS (vg_plan.f7_start_ms)
#define VG_F7_COUNT 4u
#define VG_F7_END_MS (vg_plan.f7_start_ms + 400u)
#define VG_F7_SOC_X2 6u
#define VG_F8_START_MS (vg_plan.f8_start_ms)
#define VG_F8_COUNT 10u
#define VG_F8_END_MS (vg_plan.f8_start_ms + 200u)
#define VG_F9_START_MS (vg_plan.f9_start_ms)
#define VG_F9_SILENCE_MS 40u
#define VG_F9_ALT_START_MS (vg_plan.f9_start_ms + 40u)
#define VG_F9_ALT_END_MS (vg_plan.f9_start_ms + 160u)
#define VG_F9_END_MS (vg_plan.f9_start_ms + 160u)
#define VG_F9_SPEED_OFFSET_X100 100u /* 1 km/h: a plausible value, only the CRC is wrong */
/* F10: pairs of good frames 10 ms apart, then a gap of 37 ms. The 47 ms cycle slides past the
 * 50 ms of 0x300 in 3 ms steps, so frames are assembled at every age around the 30 ms limit. */
#define VG_F10_START_MS (vg_plan.f10_start_ms)
#define VG_F10_CYCLES 36u
#define VG_F10_PERIOD_MS 47u
#define VG_F10_END_MS (vg_plan.f10_start_ms + VG_F10_CYCLES * VG_F10_PERIOD_MS)
#define VG_F11A_START_MS (vg_plan.f11a_start_ms)
#define VG_F11A_END_MS (vg_plan.f11a_start_ms + 100u)
#define VG_F11B_START_MS (vg_plan.f11b_start_ms)
#define VG_F11B_END_MS (vg_plan.f11b_start_ms + 100u)
#define VG_F11B_SPEED_OFFSET_X100 4000u
/* F12: 0x110 frames, two with a bad CRC, then three with DLC 7. */
#define VG_F12_START_MS (vg_plan.f12_start_ms)
#define VG_F12_BAD_CRC_END_MS (vg_plan.f12_start_ms + 20u)
#define VG_F12_END_MS (vg_plan.f12_start_ms + 50u)
/* F13: 0x130 frames with DLC 7 and BrakeFault 1 whose CRC over seven bytes is 0, the value a
 * receiver finds in the byte that was not sent: only the DLC gives them away.
 * The 0x130 just before F6 jumps by 3: who keeps the old reference loses the next 280 ms. */
#define VG_F13_START_MS (VG_F6_END_MS + 100u)
#define VG_F13_END_MS (VG_F6_END_MS + 300u)

/* F14: 0x101 beyond 409.5 km/h, 0x1A0 with SoC 127.5 % and a power beyond +127 kW, then beyond -127 kW. */
#define VG_F14_START_MS (vg_plan.f14_start_ms)
#define VG_F14_SIGN_MS (vg_plan.f14_start_ms + 300u)
#define VG_F14_END_MS (vg_plan.f14_start_ms + 600u)
#define VG_F14_SOC_X2 255u

void vg_plan_init(uint32_t seed);

extern struct vg_profile_row vg_speed_table[];
extern const uint32_t vg_speed_table_len;
extern struct vg_door_row vg_door_table[];
extern const uint32_t vg_door_table_len;
extern struct vg_packi_row vg_packi_table[];
extern const uint32_t vg_packi_table_len;

void vg_profile_at(uint32_t t_ms, uint16_t *speed_x100, uint8_t *gear, uint8_t *rtd);
uint8_t vg_doors_at(uint32_t t_ms);
uint8_t vg_soc_x2_at(uint32_t t_ms);
int16_t vg_packi_x10_at(uint32_t t_ms);
void vg_f3_fake_values(uint32_t seed, struct vg_f3_fake *out);

#endif
