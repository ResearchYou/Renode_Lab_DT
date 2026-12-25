#include "gara_audio.h"

int16_t q15_sat(int32_t value)
{
	/* TODO: a value outside the 16-bit range must become the nearest limit. The cast wraps it instead. */
	return (int16_t)value;
}
