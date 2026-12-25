#include "shift.h"

#include <stddef.h>

struct vg_profile_row vg_speed_table[] = {
    {0u, 0u, 0u, 0u},
    {1000u, 0u, 0u, 1u},
    {1500u, 0u, 1u, 1u},
    {2000u, 1000u, 1u, 1u},
    {3000u, 3000u, 1u, 1u},
    {4000u, 5000u, 1u, 1u},
    {5500u, 4000u, 1u, 1u},
    {6000u, 3500u, 1u, 1u},
    {6500u, 2500u, 1u, 1u},
    {7000u, 1000u, 1u, 1u},
    {7500u, 0u, 1u, 1u},
    {8500u, 1000u, 1u, 1u},
    {9000u, 2500u, 1u, 1u},
    {9500u, 3500u, 1u, 1u},
    {10000u, 4500u, 1u, 1u},
    {11000u, 5000u, 1u, 1u},
    {12500u, 4500u, 1u, 1u},
    {13000u, 4000u, 1u, 1u},
    {14000u, 3000u, 1u, 1u},
    {15000u, 1000u, 1u, 1u},
    {16000u, 0u, 1u, 1u},
    {18000u, 2000u, 1u, 1u},
    {20000u, 5000u, 1u, 1u},
    {22000u, 3500u, 1u, 1u},
    {24000u, 1500u, 1u, 1u},
    {25000u, 500u, 1u, 1u},
    {26000u, 0u, 1u, 1u},
    {28000u, 1000u, 1u, 1u},
    {29000u, 3000u, 1u, 1u},
};
const uint32_t vg_speed_table_len = sizeof(vg_speed_table) / sizeof(vg_speed_table[0]);

struct vg_door_row vg_door_table[] = {
    {0u, 0x0u},
    {7550u, 0x1u},
    {8350u, 0x0u},
    {16150u, 0x1u},
    {16650u, 0x3u},
    {17350u, 0x0u},
    {26450u, 0x4u},
    {26850u, 0xFu},
    {27450u, 0x0u},
};
const uint32_t vg_door_table_len = sizeof(vg_door_table) / sizeof(vg_door_table[0]);

/* Pack current by driving phase before F5: -60.0 A accelerating, +45.0 A braking,
 * 0 at standstill/cruise.  F5 (from 26.0 s) replaces it with -180.0 A. */
struct vg_packi_row vg_packi_table[] = {
    {0u, 0},
    {2000u, -600},
    {5500u, 450},
    {7500u, 0},
    {8500u, -600},
    {11000u, 0},
    {12500u, 450},
    {16000u, 0},
    {18000u, -600},
    {22000u, 450},
    {26000u, 0},
};
const uint32_t vg_packi_table_len = sizeof(vg_packi_table) / sizeof(vg_packi_table[0]);

void vg_profile_at(uint32_t t_ms, uint16_t *speed_x100, uint8_t *gear, uint8_t *rtd)
{
    const struct vg_profile_row *row = &vg_speed_table[0];

    for (uint32_t i = 0; i < vg_speed_table_len && vg_speed_table[i].t_ms <= t_ms; i++) {
        row = &vg_speed_table[i];
    }
    *speed_x100 = row->speed_x100;
    *gear = row->gear;
    *rtd = row->rtd;
}

uint8_t vg_doors_at(uint32_t t_ms)
{
    uint8_t doors = 0;

    for (uint32_t i = 0; i < vg_door_table_len && vg_door_table[i].t_ms <= t_ms; i++) {
        doors = vg_door_table[i].doors;
    }
    return doors;
}

uint8_t vg_soc_x2_at(uint32_t t_ms)
{
    int steps = (int)(t_ms / 2000u);
    int soc = (int)vg_plan.soc_start_x2 - steps;

    if (soc < 0) {
        soc = 0;
    }
    return (uint8_t)soc;
}

int16_t vg_packi_x10_at(uint32_t t_ms)
{
    int16_t value = vg_packi_table[0].packi_x10;

    for (uint32_t i = 0; i < vg_packi_table_len && vg_packi_table[i].t_ms <= t_ms; i++) {
        value = vg_packi_table[i].packi_x10;
    }
    return value;
}

static uint32_t xorshift32(uint32_t state)
{
    state ^= state << 13;
    state ^= state >> 17;
    state ^= state << 5;
    return state;
}

void vg_f3_fake_values(uint32_t seed, struct vg_f3_fake *out)
{
    uint32_t state = seed;

    if (state == 0u) {
        state = 0x9E3779B9u;
    }
    state = xorshift32(state);
    out->speed_x100 = (uint16_t)(17500u + (state % 1001u));
    state = xorshift32(state);
    out->gear = (uint8_t)(state % 8u);
    state = xorshift32(state);
    out->rtd = (uint8_t)(state % 2u);
    state = xorshift32(state);
    out->abs_active = (uint8_t)(state % 2u);
    out->brake_fault = 1u;
}

struct vg_plan vg_plan;

static uint32_t draw_state;

static uint32_t draw(uint32_t n)
{
    draw_state = xorshift32(draw_state);
    return (draw_state >> 8) % n;
}

/* Every node calls this with the same seed and gets the same plan. Draw in a fixed order. */
void vg_plan_init(uint32_t seed)
{
    uint8_t last = 0u;

    draw_state = (seed ^ 0xA3C59AC3u) != 0u ? (seed ^ 0xA3C59AC3u) : 1u;
    for (int i = 0; i < 4; i++) {
        (void)draw(2u);
    }
    vg_plan.base_us = 500u * draw(100u);
    vg_plan.f1_start_ms = 6000u + 10u * draw(30u);
    vg_plan.f2_start_ms = 9000u + 10u * draw(25u);
    vg_plan.f3_start_ms = 12000u + draw(400u);
    vg_plan.f6_start_ms = 20000u + 20u * draw(10u);
    vg_plan.f7_start_ms = 22000u + 100u * draw(4u);
    vg_plan.f8_start_ms = 23000u + 20u * draw(15u);
    vg_plan.f9_start_ms = 3000u + 10u * draw(50u);
    vg_plan.f10_start_ms = 3800u + 10u * draw(30u);
    vg_plan.f11a_start_ms = 10500u + 10u * draw(20u);
    vg_plan.f11b_start_ms = 11000u + 10u * draw(20u);
    vg_plan.f12_start_ms = 9600u + 10u * draw(20u);
    vg_plan.soc_start_x2 = (uint8_t)(150u - draw(20u));
    vg_plan.packv_x10 = (uint16_t)(3500u + draw(200u));
    vg_plan.half_packi_x10 = (int16_t)(-20 - 40 * (int)draw(6u));
    vg_plan.wrong_key_xor[0] = 0xA5A5A5A5u;
    vg_plan.wrong_key_xor[1] = 1u << (8u + draw(24u));
    vg_plan.wrong_key_xor[2] = 1u; /* the nearest wrong key */
    vg_plan.fc_block_size = (uint8_t)(2u + draw(3u));
    vg_plan.fc_stmin_ms = (uint8_t)(8u + draw(8u));
    vg_plan.fc_delay_ms = 15u + draw(15u);
    for (int i = 0; i < 4; i++) {
        vg_plan.wrong_keys[i] = (uint8_t)draw(3u);
    }
    vg_plan.extra_writes = draw(1u << 16);
    vg_plan.s3_first = (uint8_t)draw(2u);
    for (uint32_t i = 1u; i < vg_speed_table_len; i++) {
        vg_speed_table[i].t_ms += 10u * draw(20u);
        if (vg_speed_table[i].speed_x100 != 0u) {
            vg_speed_table[i].speed_x100 = (uint16_t)(vg_speed_table[i].speed_x100 + draw(200u));
        }
    }
    for (uint32_t i = 1u; i < vg_door_table_len; i++) {
        vg_door_table[i].t_ms += 10u * draw(25u);
        if (vg_door_table[i].doors != 0u) {
            uint8_t doors = (uint8_t)(1u + draw(15u));

            vg_door_table[i].doors = doors != last ? doors : (uint8_t)(doors ^ 0x5u);
            if (vg_door_table[i].doors == 0u) {
                vg_door_table[i].doors = 0xFu;
            }
        }
        last = vg_door_table[i].doors;
    }
    for (uint32_t i = 1u; i < vg_packi_table_len; i++) {
        if (vg_packi_table[i].packi_x10 != 0) {
            vg_packi_table[i].packi_x10 = (int16_t)(vg_packi_table[i].packi_x10 + (int)draw(100u));
        }
    }
    /* Drawn last: the rest of a shift stays what its seed gave before F14 existed. */
    vg_plan.f14_start_ms = 27100u + 100u * draw(3u);
    vg_plan.f14_speed_x100 = (uint16_t)(45000u + draw(20000u));
    vg_plan.f14_packi_x10 = (int16_t)(4500 + (int)draw(3500u));
    vg_plan.fc_stmin_us = (uint8_t)(0xF7u + draw(3u));
}
