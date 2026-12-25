/* VanGate message codec: field pack/unpack (raw signal counts as in vangate_dbc.h), alive
 * counter and CRC-8 SAE J1850 over the big-endian 16-bit data id and bytes 0..6.
 *
 * All pack functions zero the eight output bytes first and return 0, or -1 for a NULL
 * pointer or an out-of-range raw value.  All unpack functions decode the raw fields even
 * when the CRC is wrong and return true when the CRC (PT messages) is valid; 0x310 has no
 * E2E and returns true.
 */
#ifndef VG_CODEC_H
#define VG_CODEC_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

uint8_t vg_crc8_j1850(const uint8_t *buf, size_t len);
uint8_t vg_e2e_crc8(uint16_t data_id, const uint8_t data[8]);

typedef struct {
    uint8_t counter;
    uint16_t veh_speed_x100; /* 0.01 km/h */
    uint8_t gear;
    uint8_t ready_to_drive;
} vg_101_t;

typedef struct {
    uint8_t counter;
    uint16_t wheel_fl;
    uint16_t wheel_fr;
    uint16_t wheel_rl;
    uint16_t wheel_rr;
} vg_110_t;

typedef struct {
    uint8_t counter;
    uint8_t brake_fault;
    uint8_t abs_active;
} vg_130_t;

typedef struct {
    uint8_t counter;
    uint8_t soc_x2;      /* 0.5 % */
    uint16_t packv_x10;  /* 0.1 V */
    int16_t packi_x10;   /* 0.1 A, signed */
} vg_1a0_t;

typedef struct {
    uint8_t counter;
    uint8_t doors; /* VG_DOOR_* bits */
} vg_210_t;

typedef struct {
    uint8_t counter;
    uint16_t disp_speed_x10; /* 0.1 km/h */
    uint8_t soc_pct;
    uint8_t speed_valid;
    uint8_t brake_warn;
    uint8_t batt_low;
    int8_t pack_power_kw; /* 1 kW, signed */
} vg_300_t;

typedef struct {
    uint8_t doors; /* VG_DOOR_* bits */
} vg_310_t;

int vg_pack_101(uint8_t data[8], const vg_101_t *m);
bool vg_unpack_101(const uint8_t data[8], vg_101_t *m);
int vg_pack_110(uint8_t data[8], const vg_110_t *m);
bool vg_unpack_110(const uint8_t data[8], vg_110_t *m);
int vg_pack_130(uint8_t data[8], const vg_130_t *m);
bool vg_unpack_130(const uint8_t data[8], vg_130_t *m);
int vg_pack_1a0(uint8_t data[8], const vg_1a0_t *m);
bool vg_unpack_1a0(const uint8_t data[8], vg_1a0_t *m);
int vg_pack_210(uint8_t data[8], const vg_210_t *m);
bool vg_unpack_210(const uint8_t data[8], vg_210_t *m);
int vg_pack_300(uint8_t data[8], const vg_300_t *m);
bool vg_unpack_300(const uint8_t data[8], vg_300_t *m);
int vg_pack_310(uint8_t data[8], const vg_310_t *m);
bool vg_unpack_310(const uint8_t data[8], vg_310_t *m);

#endif