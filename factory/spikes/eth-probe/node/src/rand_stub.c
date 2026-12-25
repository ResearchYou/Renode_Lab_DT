/* Fallback deterministic randomness when no Zephyr random generator is configured. */
#include <stddef.h>
#include <stdint.h>

static uint32_t state = 0x12345678u;

void z_impl_sys_rand_get(void *dst, size_t len)
{
	uint8_t *out = (uint8_t *)dst;

	for (size_t i = 0; i < len; i++) {
		state ^= state << 13;
		state ^= state >> 17;
		state ^= state << 5;
		out[i] = (uint8_t)(state >> 24);
	}
}
