/* HALO parameter table (spec section 3): 64 uint32 entries, entry i starts at 0x01010101 * i. */
#ifndef HALO_PARAMS_H
#define HALO_PARAMS_H

#include <stdint.h>

#define HALO_PARAMS_COUNT 64u
#define HALO_PARAMS_SET_BAD_ARG 2

/* Fill table with the power-on values. */
void halo_params_init(uint32_t table[64]);

/* PARAM_SET: index = arg >> 24, value = arg & 0xFFFFFF. Returns 0, or HALO_PARAMS_SET_BAD_ARG. */
int halo_params_set(uint32_t table[64], uint32_t arg);

/* CRC-16 of the 256-byte table, entries little-endian. */
uint16_t halo_params_crc(const uint32_t table[64]);

#endif