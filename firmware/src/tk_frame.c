/* TurnKeeper: the frame codec. Yours to write; this stub builds and does nothing.
 *
 * Pure functions: no clock, no wire, no kernel calls. bash tests/run.sh runs them on your machine.
 *   tk_header_crc, tk_data_crc  return the check value before it is inverted for the bus
 *   tk_frame_build              writes a whole frame into out and returns its length
 *   tk_rx_byte                  takes one received byte; true when out holds a whole good frame
 */
#include <turnkeeper.h>

uint8_t tk_header_crc(const uint8_t *p, size_t n)
{
	ARG_UNUSED(p);
	ARG_UNUSED(n);
	return 0;
}

uint16_t tk_data_crc(const uint8_t *p, size_t n)
{
	ARG_UNUSED(p);
	ARG_UNUSED(n);
	return 0;
}

size_t tk_frame_build(uint8_t *out, uint8_t type, uint8_t dst, uint8_t src, const uint8_t *data, size_t len)
{
	ARG_UNUSED(out);
	ARG_UNUSED(type);
	ARG_UNUSED(dst);
	ARG_UNUSED(src);
	ARG_UNUSED(data);
	ARG_UNUSED(len);
	return 0;
}

bool tk_rx_byte(struct tk_rx *rx, uint8_t byte, uint32_t t_us, struct tk_frame *out)
{
	ARG_UNUSED(rx);
	ARG_UNUSED(byte);
	ARG_UNUSED(t_us);
	ARG_UNUSED(out);
	return false;
}
