#include "vault.h"

bool pin_equal(const uint8_t a[PIN_DIGITS], const uint8_t b[PIN_DIGITS])
{
	uint32_t differs = 0;

	/* Every digit is looked at, and no branch depends on one. */
	for (int i = 0; i < PIN_DIGITS; i++) {
		differs |= (uint32_t)(a[i] ^ b[i]);
	}
	return differs == 0;
}
