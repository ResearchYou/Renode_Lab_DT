/* HALO parameter and calibration tables (spec section 3): 64 uint32 entries each, all zero at
 * boot before the first CAL. */
#ifndef HALO_PARAMS_H
#define HALO_PARAMS_H

#include <stdint.h>

#define HALO_PARAMS_COUNT 64u
#define HALO_PARAMS_SET_BAD_ARG 2

/* Fill table with the power-on values: all zero. */
void halo_params_init(uint32_t table[64]);

/* PARAM_SET: index = arg >> 24, value = arg & 0xFFFFFF. Returns 0, or HALO_PARAMS_SET_BAD_ARG. */
int halo_params_set(uint32_t table[64], uint32_t arg);

/* Fill cal with the 64-point calibration table for correction (Pa, signed):
 *   cal[i] = round_half_away(5474.889 * (216.65 / (216.65 + 0.25 i))^34.1632) + correction
 * with i = 0..63. The base is the standard-atmosphere pressure at 20000 + 250 i m. */
void halo_cal_table(int32_t correction, uint32_t cal[64]);

/* Fill a calibration table with the power-on value: all zero (before the first CAL). */
void halo_cal_init(uint32_t cal[64]);

/* CRC-16 of the 256-byte parameter table followed by the 256-byte calibration table, each
 * entry little-endian. */
uint16_t halo_params_crc(const uint32_t table[64], const uint32_t cal[64]);

#endif