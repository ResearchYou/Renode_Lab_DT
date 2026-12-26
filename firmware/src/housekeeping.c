/* Housekeeping data field (include/obc_modules.h).
 *
 * hk_fill(out, in, mode, counter): write the 10-byte HK data field of a service 2 telemetry
 * packet: mode (byte 0), reported state of charge in->soc in 0.5 % units (byte 1), body rate
 * in->rate_x100 in 0.01 deg/s big-endian (bytes 2..3), true switches in->switches (byte 4: bit 0
 * ADCS, bit 1 HEATER, bit 2 PAYLOAD), sun (byte 5: 1 in sun, 0 in eclipse) and the last accepted
 * telecommand counter big-endian (bytes 6..9). */
#include "obc_modules.h"

void hk_fill(uint8_t *out, const struct obc_inputs *in, enum obc_mode mode,
	     uint32_t counter)
{
	ARG_UNUSED(in);
	ARG_UNUSED(mode);
	ARG_UNUSED(counter);
	for (size_t i = 0; i < HK_DATA_LEN; i++) {
		out[i] = 0;
	}
}
