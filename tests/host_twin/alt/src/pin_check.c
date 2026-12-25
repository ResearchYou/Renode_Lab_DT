/* A second correct solution, written another way: the checks must not depend on the reference's habits. */
#include "vault.h"

static uint32_t packed(const uint8_t *d)
{
	uint32_t word = 0;

	for (int i = 0; i < PIN_DIGITS; i++) {
		word = word * 16 + d[i];
	}
	return word;
}

bool pin_equal(const uint8_t a[PIN_DIGITS], const uint8_t b[PIN_DIGITS])
{
	return packed(a) == packed(b);
}
