#ifndef TWIN_ZEPHYR_BYTEORDER_H
#define TWIN_ZEPHYR_BYTEORDER_H

#include <stdint.h>

#define sys_cpu_to_be16(v) __builtin_bswap16(v)
#define sys_be16_to_cpu(v) __builtin_bswap16(v)
#define sys_cpu_to_be32(v) __builtin_bswap32(v)
#define sys_be32_to_cpu(v) __builtin_bswap32(v)

static inline uint16_t sys_get_be16(const uint8_t p[2])
{
	return (uint16_t)((p[0] << 8) | p[1]);
}

static inline void sys_put_be16(uint16_t v, uint8_t p[2])
{
	p[0] = v >> 8;
	p[1] = v & 0xFF;
}

static inline uint16_t sys_get_le16(const uint8_t p[2])
{
	return (uint16_t)((p[1] << 8) | p[0]);
}

static inline void sys_put_le16(uint16_t v, uint8_t p[2])
{
	p[0] = v & 0xFF;
	p[1] = v >> 8;
}

#endif
